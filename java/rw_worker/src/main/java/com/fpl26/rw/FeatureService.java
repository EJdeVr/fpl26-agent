package com.fpl26.rw;

import com.fpl26.rw.dto.FeatureResponse;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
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
        FeatureExtractionConfig featureConfig = parseFeatureExtractionConfig(paramsJson);
        if (!Files.isRegularFile(checkpointPath)) {
            throw new IOException("Checkpoint file does not exist: " + checkpointPath);
        }
        long byteCount = Files.size(checkpointPath);
        Design design = store.requireCurrentForFeatures(checkpointPath, expectedByteCount, expectedSha256);
        List<TimingGraphService.ContestPath> contestPaths = parseContestPaths(paramsJson);
        ResourceCounts resourceCounts = countResources(design);
        TimingGraphService.CriticalPathSummary pathSummary =
            timingGraphService.extractCriticalPathSummary(
                design,
                featureConfig.criticalPathCount,
                featureConfig.highFanoutMin,
                featureConfig.detourTopN,
                contestPaths
            );
        GeometryService.GeometrySummary geometrySummary =
            geometryService.summarizeGeometry(
                design,
                pathSummary,
                featureConfig.routeFragilityDetourRatioMin,
                featureConfig.siteHeadroomMarginTiles
            );
        EndpointMix endpointMix = endpointMix(pathSummary);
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
            resourceCounts.clockNetCount,
            resourceCounts.maxNetFanout,
            resourceCounts.meanNetFanout,
            pathSummary.pathCount,
            pathSummary.source,
            pathSummary.netDelayFractionTop20Mean,
            pathSummary.logicDelayFractionTop20Mean,
            pathSummary.sharedNetCountTop20,
            pathSummary.sharedCellCountTop20,
            pathSummary.maxSharedNetPathCount,
            pathSummary.maxSharedCellPathCount,
            pathSummary.maxDetourRatio,
            pathSummary.meanDetourRatioTop10,
            geometrySummary.pathSpreadTilesMean,
            geometrySummary.pathSpreadTilesMax,
            geometrySummary.criticalRegionClbSiteHeadroom,
            pathSummary.fanoutHotNetCount,
            pathSummary.maxHotNetFanout,
            pathSummary.fanoutClusterScore,
            pathSummary.fanoutClusterScoreMax,
            geometrySummary.congestionScore,
            geometrySummary.clockRegionSpanMean,
            geometrySummary.hardBlockCrossingScore,
            endpointMix.clb,
            endpointMix.dsp,
            endpointMix.bram,
            endpointMix.uram,
            geometrySummary.routeFragilityScore
        ).toJsonFields();
    }

    private static List<TimingGraphService.ContestPath> parseContestPaths(String paramsJson) {
        String pathsJson = JsonSupport.requiredArrayField(paramsJson, "contest_critical_paths");
        List<String> pathObjects = JsonSupport.objectArrayItems(pathsJson);
        if (pathObjects.isEmpty()) {
            throw new IllegalArgumentException("contest_critical_paths must contain at least one path");
        }
        List<TimingGraphService.ContestPath> paths = new ArrayList<>();
        for (String pathJson : pathObjects) {
            paths.add(
                new TimingGraphService.ContestPath(
                    JsonSupport.requiredIntField(pathJson, "path_index"),
                    JsonSupport.requiredDoubleField(pathJson, "slack_ns"),
                    JsonSupport.requiredDoubleField(pathJson, "requirement_ns"),
                    JsonSupport.requiredDoubleField(pathJson, "datapath_delay_ns"),
                    JsonSupport.requiredDoubleField(pathJson, "net_delay_ns"),
                    JsonSupport.requiredDoubleField(pathJson, "logic_delay_ns"),
                    JsonSupport.requiredIntField(pathJson, "logic_levels"),
                    JsonSupport.requiredStringField(pathJson, "group"),
                    JsonSupport.requiredStringField(pathJson, "startpoint_pin"),
                    JsonSupport.requiredStringField(pathJson, "endpoint_pin"),
                    JsonSupport.stringArrayField(pathJson, "pins"),
                    JsonSupport.stringArrayField(pathJson, "cells"),
                    JsonSupport.stringArrayField(pathJson, "nets"),
                    JsonSupport.stringArrayField(pathJson, "net_source_pins"),
                    JsonSupport.stringArrayField(pathJson, "net_sink_pins")
                )
            );
        }
        return paths;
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
        int clockNetCount = 0;
        int maxNetFanout = 0;
        long fanoutTotal = 0L;
        for (Net ignored : design.getNets()) {
            netCount++;
            int fanout = Math.max(0, ignored.getFanOut());
            fanoutTotal += fanout;
            maxNetFanout = Math.max(maxNetFanout, fanout);
            if (ignored.isClockNet()) {
                clockNetCount++;
            }
        }
        double meanNetFanout = netCount == 0 ? 0.0 : (double) fanoutTotal / (double) netCount;
        return new ResourceCounts(
            lutCount,
            ffCount,
            dspCount,
            bramCount,
            uramCount,
            cellCount,
            netCount,
            clockNetCount,
            maxNetFanout,
            meanNetFanout
        );
    }

    private static EndpointMix endpointMix(TimingGraphService.CriticalPathSummary pathSummary) {
        int clb = pathSummary.endpointTypeCounts.getOrDefault("clb", 0);
        int dsp = pathSummary.endpointTypeCounts.getOrDefault("dsp", 0);
        int bram = pathSummary.endpointTypeCounts.getOrDefault("bram", 0);
        int uram = pathSummary.endpointTypeCounts.getOrDefault("uram", 0);
        int total = clb + dsp + bram + uram;
        if (total <= 0) {
            return new EndpointMix(0.0, 0.0, 0.0, 0.0);
        }
        return new EndpointMix(
            (double) clb / (double) total,
            (double) dsp / (double) total,
            (double) bram / (double) total,
            (double) uram / (double) total
        );
    }

    private static FeatureExtractionConfig parseFeatureExtractionConfig(String paramsJson) {
        String featureJson = JsonSupport.requiredObjectField(paramsJson, "feature_extraction");
        int criticalPathCount = JsonSupport.requiredIntField(featureJson, "critical_path_count");
        int detourTopN = JsonSupport.requiredIntField(featureJson, "detour_top_n");
        int highFanoutMin = JsonSupport.requiredIntField(featureJson, "high_fanout_min");
        double routeFragilityDetourRatioMin = JsonSupport.requiredDoubleField(
            featureJson,
            "route_fragility_detour_ratio_min"
        );
        int siteHeadroomMarginTiles = JsonSupport.requiredIntField(
            featureJson,
            "site_headroom_margin_tiles"
        );
        if (criticalPathCount <= 0) {
            throw new IllegalArgumentException("feature_extraction.critical_path_count must be positive");
        }
        if (detourTopN <= 0) {
            throw new IllegalArgumentException("feature_extraction.detour_top_n must be positive");
        }
        if (highFanoutMin < 0) {
            throw new IllegalArgumentException("feature_extraction.high_fanout_min must be non-negative");
        }
        if (!Double.isFinite(routeFragilityDetourRatioMin) || routeFragilityDetourRatioMin < 1.0) {
            throw new IllegalArgumentException(
                "feature_extraction.route_fragility_detour_ratio_min must be finite and >= 1.0"
            );
        }
        if (siteHeadroomMarginTiles < 0) {
            throw new IllegalArgumentException(
                "feature_extraction.site_headroom_margin_tiles must be non-negative"
            );
        }
        return new FeatureExtractionConfig(
            criticalPathCount,
            detourTopN,
            highFanoutMin,
            routeFragilityDetourRatioMin,
            siteHeadroomMarginTiles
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
        private final int clockNetCount;
        private final int maxNetFanout;
        private final double meanNetFanout;

        private ResourceCounts(
            int lutCount,
            int ffCount,
            int dspCount,
            int bramCount,
            int uramCount,
            int cellCount,
            int netCount,
            int clockNetCount,
            int maxNetFanout,
            double meanNetFanout
        ) {
            this.lutCount = lutCount;
            this.ffCount = ffCount;
            this.dspCount = dspCount;
            this.bramCount = bramCount;
            this.uramCount = uramCount;
            this.cellCount = cellCount;
            this.netCount = netCount;
            this.clockNetCount = clockNetCount;
            this.maxNetFanout = maxNetFanout;
            this.meanNetFanout = meanNetFanout;
        }
    }

    private static final class FeatureExtractionConfig {
        private final int criticalPathCount;
        private final int detourTopN;
        private final int highFanoutMin;
        private final double routeFragilityDetourRatioMin;
        private final int siteHeadroomMarginTiles;

        private FeatureExtractionConfig(
            int criticalPathCount,
            int detourTopN,
            int highFanoutMin,
            double routeFragilityDetourRatioMin,
            int siteHeadroomMarginTiles
        ) {
            this.criticalPathCount = criticalPathCount;
            this.detourTopN = detourTopN;
            this.highFanoutMin = highFanoutMin;
            this.routeFragilityDetourRatioMin = routeFragilityDetourRatioMin;
            this.siteHeadroomMarginTiles = siteHeadroomMarginTiles;
        }
    }

    private static final class EndpointMix {
        private final double clb;
        private final double dsp;
        private final double bram;
        private final double uram;

        private EndpointMix(double clb, double dsp, double bram, double uram) {
            this.clb = clb;
            this.dsp = dsp;
            this.bram = bram;
            this.uram = uram;
        }
    }
}
