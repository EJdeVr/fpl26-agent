package com.fpl26.rw;

import static com.fpl26.rw.CandidateGroupConstants.*;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.Node;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Tile;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

final class CandidateGroupConstants {
    static final String MAPPING_SCHEMA_VERSION = "rapidwright_mapping_report_v1";
    static final String ENRICHMENT_SCHEMA_VERSION = "rapidwright_enrichment_v2";
    static final String GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER =
        "critical_path_branch_cluster";
    static final String GROUP_KIND_EXACT_SEED_BOUNDARY = "exact_seed_boundary";
    static final String SOURCE = "RapidWright routed DCP";
    static final String FANOUT_SOURCE = "RapidWright netlist/connectivity";
    static final String ROUTE_PRESSURE_MODE_PATH_GROUP = "path_group_region";
    static final String BALANCE_DEFINITION =
        "Interior logic cells only; excludes launch/capture endpoints.";
    static final String CLOCK_REGION_SPAN_DEFINITION =
        "Distinct RapidWright clock regions touched by resolved candidate-group cells.";
    static final int DEFAULT_CLB_HEADROOM_EXPANSION_TILES = 8;
    static final int DEFAULT_MAX_ROUTE_BRANCHES_PER_GROUP = 64;
    static final int DEFAULT_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT = 256;
    static final int DEFAULT_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT = 1024;
    static final int DEFAULT_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY = 65536;
    static final int DEFAULT_MAX_BRANCH_WALK_PIPS = 32768;
    static final int DEFAULT_MAX_HOT_NETS_PER_GROUP = 32;
    static final int DEFAULT_HOT_NET_EVALUATION_LIMIT = 128;
    static final int DEFAULT_MAX_HOT_NET_SINK_PINS = 8192;
    static final int DEFAULT_MAX_FANOUT_DIAGNOSTICS_PER_GROUP = 1024;
    static final int DEFAULT_ROUTE_PRESSURE_WINDOW_WIDTH = 5;
    static final int DEFAULT_ROUTE_PRESSURE_WINDOW_HEIGHT = 5;
    static final int DEFAULT_MAX_ROUTE_PRESSURE_REGIONS = 25;
    static final int DEFAULT_MAX_OVERLAP_REGIONS_PER_GROUP = 25;
    static final int DEFAULT_HIGH_FANOUT_MIN = 100;

    private CandidateGroupConstants() {
    }
}


final class CandidateGroupRequest {
    final java.nio.file.Path checkpointPath;
    final long expectedByteCount;
    final String expectedSha256;
    final boolean mappingOnly;
    final String targetClock;
    final int highFanoutMin;
    final EnrichmentOptions options;
    final java.util.List<GroupInput> groups;

    CandidateGroupRequest(
        java.nio.file.Path checkpointPath,
        long expectedByteCount,
        String expectedSha256,
        boolean mappingOnly,
        String targetClock,
        int highFanoutMin,
        EnrichmentOptions options,
        java.util.List<GroupInput> groups
    ) {
        this.checkpointPath = checkpointPath;
        this.expectedByteCount = expectedByteCount;
        this.expectedSha256 = expectedSha256;
        this.mappingOnly = mappingOnly;
        this.targetClock = targetClock;
        this.highFanoutMin = highFanoutMin;
        this.options = options;
        this.groups = groups;
    }
}

final class CandidateGroupResult {
    final java.util.List<GroupMapping> groups;
    final Summary summary;
    final CandidateGroupEnrichmentResult enrichment;

    CandidateGroupResult(
        java.util.List<GroupMapping> groups,
        Summary summary,
        CandidateGroupEnrichmentResult enrichment
    ) {
        this.groups = groups;
        this.summary = summary;
        this.enrichment = enrichment;
    }
}

final class CandidateGroupEnrichmentResult {
    final java.util.List<GeometryResult> geometries;
    final java.util.List<GeometryResult> worstPathGeometries;
    final java.util.List<WorstPathStructureResult> worstPathStructures;
    final java.util.List<RouteBranchResult> routeBranchResults;
    final java.util.List<WorstPathRouteResult> worstPathRouteResults;
    final java.util.List<FanoutResult> fanoutResults;
    final java.util.List<CriticalNetReuseResult> criticalNetReuseResults;
    final java.util.List<OverlapResult> overlapResults;
    final DcpAnalysisCache.CacheMetrics analysisCacheMetrics;

    CandidateGroupEnrichmentResult(
        java.util.List<GeometryResult> geometries,
        java.util.List<GeometryResult> worstPathGeometries,
        java.util.List<WorstPathStructureResult> worstPathStructures,
        java.util.List<RouteBranchResult> routeBranchResults,
        java.util.List<WorstPathRouteResult> worstPathRouteResults,
        java.util.List<FanoutResult> fanoutResults,
        java.util.List<CriticalNetReuseResult> criticalNetReuseResults,
        java.util.List<OverlapResult> overlapResults,
        DcpAnalysisCache.CacheMetrics analysisCacheMetrics
    ) {
        this.geometries = geometries;
        this.worstPathGeometries = worstPathGeometries;
        this.worstPathStructures = worstPathStructures;
        this.routeBranchResults = routeBranchResults;
        this.worstPathRouteResults = worstPathRouteResults;
        this.fanoutResults = fanoutResults;
        this.criticalNetReuseResults = criticalNetReuseResults;
        this.overlapResults = overlapResults;
        this.analysisCacheMetrics = analysisCacheMetrics;
    }
}

final class EnrichmentOptions {
    final int routeBranchCandidateEvaluationLimit;
    final int maxEmittedRouteBranchesPerGroup;
    final int routeBranchDiagnosticEmitLimit;
    final int maxNetPipsForBranchGeometry;
    final int maxBranchWalkPips;
    final int hotNetEvaluationLimit;
    final int maxEmittedHotNetsPerGroup;
    final int maxHotNetSinkPins;
    final int fanoutDiagnosticEmitLimit;
    final int routePressureWindowWidth;
    final int routePressureWindowHeight;
    final int maxRoutePressureRegions;
    final int maxOverlapRegionsPerGroup;
    final int clbHeadroomExpansionTiles;

    EnrichmentOptions(
        int routeBranchCandidateEvaluationLimit,
        int maxEmittedRouteBranchesPerGroup,
        int routeBranchDiagnosticEmitLimit,
        int maxNetPipsForBranchGeometry,
        int maxBranchWalkPips,
        int hotNetEvaluationLimit,
        int maxEmittedHotNetsPerGroup,
        int maxHotNetSinkPins,
        int fanoutDiagnosticEmitLimit,
        int routePressureWindowWidth,
        int routePressureWindowHeight,
        int maxRoutePressureRegions,
        int maxOverlapRegionsPerGroup,
        int clbHeadroomExpansionTiles
    ) {
        this.routeBranchCandidateEvaluationLimit = routeBranchCandidateEvaluationLimit;
        this.maxEmittedRouteBranchesPerGroup = maxEmittedRouteBranchesPerGroup;
        this.routeBranchDiagnosticEmitLimit = routeBranchDiagnosticEmitLimit;
        this.maxNetPipsForBranchGeometry = maxNetPipsForBranchGeometry;
        this.maxBranchWalkPips = maxBranchWalkPips;
        this.hotNetEvaluationLimit = hotNetEvaluationLimit;
        this.maxEmittedHotNetsPerGroup = maxEmittedHotNetsPerGroup;
        this.maxHotNetSinkPins = maxHotNetSinkPins;
        this.fanoutDiagnosticEmitLimit = fanoutDiagnosticEmitLimit;
        this.routePressureWindowWidth = routePressureWindowWidth;
        this.routePressureWindowHeight = routePressureWindowHeight;
        this.maxRoutePressureRegions = maxRoutePressureRegions;
        this.maxOverlapRegionsPerGroup = maxOverlapRegionsPerGroup;
        this.clbHeadroomExpansionTiles = clbHeadroomExpansionTiles;
    }
}


final class GroupInput {
    final String candidateGroupId;
    final String generatedGroupName;
    final String groupKind;
    final boolean noThroughFallback;
    final List<String> fromSet;
    final List<String> toSet;
    final List<String> coveredSeedPathIds;
    final String coveredSeedPathsJson;
    final String seedPathId;
    final List<SeedPathInput> coveredSeedPaths;
    final String matchAnchorJson;
    final String emitThroughJson;
    final String groupPathCommand;
    final String firstDataSourcePin;
    final List<String> timingEndpointPins;
    final List<String> captureDataPins;
    final List<String> orderedPins;
    final List<String> orderedCells;
    final List<String> orderedNets;
    final List<RouteBranchObservation> routeBranchObservations;
    final int representativePathCount;
    final String vivadoPathEvidenceLimitsJson;
    final String mappingPayloadLimitsJson;

    GroupInput(
        String candidateGroupId,
        String generatedGroupName,
        String groupKind,
        boolean noThroughFallback,
        List<String> fromSet,
        List<String> toSet,
        List<String> coveredSeedPathIds,
        String coveredSeedPathsJson,
        String seedPathId,
        List<SeedPathInput> coveredSeedPaths,
        String matchAnchorJson,
        String emitThroughJson,
        String groupPathCommand,
        String firstDataSourcePin,
        List<String> timingEndpointPins,
        List<String> captureDataPins,
        List<String> orderedPins,
        List<String> orderedCells,
        List<String> orderedNets,
        List<RouteBranchObservation> routeBranchObservations,
        int representativePathCount,
        String vivadoPathEvidenceLimitsJson,
        String mappingPayloadLimitsJson
    ) {
        this.candidateGroupId = candidateGroupId;
        this.generatedGroupName = generatedGroupName;
        this.groupKind = groupKind;
        this.noThroughFallback = noThroughFallback;
        this.fromSet = fromSet;
        this.toSet = toSet;
        this.coveredSeedPathIds = coveredSeedPathIds;
        this.coveredSeedPathsJson = coveredSeedPathsJson;
        this.seedPathId = seedPathId;
        this.coveredSeedPaths = coveredSeedPaths;
        this.matchAnchorJson = matchAnchorJson;
        this.emitThroughJson = emitThroughJson;
        this.groupPathCommand = groupPathCommand;
        this.firstDataSourcePin = firstDataSourcePin;
        this.timingEndpointPins = timingEndpointPins;
        this.captureDataPins = captureDataPins;
        this.orderedPins = orderedPins;
        this.orderedCells = orderedCells;
        this.orderedNets = orderedNets;
        this.routeBranchObservations = routeBranchObservations;
        this.representativePathCount = representativePathCount;
        this.vivadoPathEvidenceLimitsJson = vivadoPathEvidenceLimitsJson;
        this.mappingPayloadLimitsJson = mappingPayloadLimitsJson;
    }
}

final class SeedPathInput {
    final String pathId;
    final int pathRank;
    final List<String> orderedPins;
    final List<String> orderedNets;
    final List<String> netSourcePins;
    final List<String> netSinkPins;
    final String timingStartpointPin;
    final String timingEndpointPin;
    final String firstDataSourcePin;
    final String captureDataPin;

    SeedPathInput(
        String pathId,
        int pathRank,
        List<String> orderedPins,
        List<String> orderedNets,
        List<String> netSourcePins,
        List<String> netSinkPins,
        String timingStartpointPin,
        String timingEndpointPin,
        String firstDataSourcePin,
        String captureDataPin
    ) {
        if (pathRank < 1) {
            throw new IllegalArgumentException("seed path_rank must be positive");
        }
        if (pathId == null || pathId.isBlank()) {
            throw new IllegalArgumentException("seed path_id must be non-empty");
        }
        if (orderedPins == null || orderedPins.isEmpty()) {
            throw new IllegalArgumentException("seed ordered_pins must be non-empty");
        }
        if (orderedNets == null || orderedNets.isEmpty()) {
            throw new IllegalArgumentException("seed ordered_nets must be non-empty");
        }
        if (netSourcePins == null || netSinkPins == null) {
            throw new IllegalArgumentException("seed net source/sink pin lists must be present");
        }
        if (orderedNets.size() != netSourcePins.size() || orderedNets.size() != netSinkPins.size()) {
            throw new IllegalArgumentException(
                "seed ordered_nets, net_source_pins, and net_sink_pins must align"
            );
        }
        if (timingStartpointPin == null || timingStartpointPin.isBlank()) {
            throw new IllegalArgumentException("seed timing_startpoint_pin must be non-empty");
        }
        if (timingEndpointPin == null || timingEndpointPin.isBlank()) {
            throw new IllegalArgumentException("seed timing_endpoint_pin must be non-empty");
        }
        this.pathId = pathId;
        this.pathRank = pathRank;
        this.orderedPins = orderedPins;
        this.orderedNets = orderedNets;
        this.netSourcePins = netSourcePins;
        this.netSinkPins = netSinkPins;
        this.timingStartpointPin = timingStartpointPin;
        this.timingEndpointPin = timingEndpointPin;
        this.firstDataSourcePin =
            firstDataSourcePin == null || firstDataSourcePin.isBlank()
                ? timingStartpointPin
                : firstDataSourcePin;
        this.captureDataPin =
            captureDataPin == null || captureDataPin.isBlank()
                ? timingEndpointPin
                : captureDataPin;
    }
}

final class CellTypeCounts {
    int lut;
    int ff;
    int carry;
    int dsp;
    int bram;
    int uram;
    int srl;
    int muxf;
    int other;

    void increment(String category) {
        switch (category) {
            case "lut":
                lut++;
                break;
            case "ff":
                ff++;
                break;
            case "carry":
                carry++;
                break;
            case "dsp":
                dsp++;
                break;
            case "bram":
                bram++;
                break;
            case "uram":
                uram++;
                break;
            case "srl":
                srl++;
                break;
            case "muxf":
                muxf++;
                break;
            default:
                other++;
                break;
        }
    }
}

final class WorstPathStructureResult {
    final CellTypeCounts cellTypeCounts;
    final int longestLutChain;
    final int longestCarryChain;
    final String startpointCellType;
    final String endpointCellType;
    final int orderedAdjacentDedupedCellCount;

    WorstPathStructureResult(
        CellTypeCounts cellTypeCounts,
        int longestLutChain,
        int longestCarryChain,
        String startpointCellType,
        String endpointCellType,
        int orderedAdjacentDedupedCellCount
    ) {
        this.cellTypeCounts = cellTypeCounts;
        this.longestLutChain = longestLutChain;
        this.longestCarryChain = longestCarryChain;
        this.startpointCellType = startpointCellType;
        this.endpointCellType = endpointCellType;
        this.orderedAdjacentDedupedCellCount = orderedAdjacentDedupedCellCount;
    }
}

final class LoadGeometryResult {
    final BBox loadBbox;
    final List<SinkPoint> sinkPoints;
    final int unresolvedLoadPinCount;
    final int sinkScanLimit;
    final int sinkScanSourceCount;
    final int sinkScanInspectedCount;
    final int sinkScanOmittedCount;
    final String loadGeometryStatus;
    final String samplingPolicy;
    final String loadGeometryUnavailableReason;
    final boolean sampledMetricsAreExact;
    final boolean sinkScanApiMaterializedFullList;

    LoadGeometryResult(
        BBox loadBbox,
        List<SinkPoint> sinkPoints,
        int unresolvedLoadPinCount,
        int sinkScanLimit,
        int sinkScanSourceCount,
        int sinkScanInspectedCount,
        int sinkScanOmittedCount,
        String loadGeometryStatus,
        String samplingPolicy,
        String loadGeometryUnavailableReason,
        boolean sampledMetricsAreExact,
        boolean sinkScanApiMaterializedFullList
    ) {
        this.loadBbox = loadBbox;
        this.sinkPoints = sinkPoints;
        this.unresolvedLoadPinCount = unresolvedLoadPinCount;
        this.sinkScanLimit = sinkScanLimit;
        this.sinkScanSourceCount = sinkScanSourceCount;
        this.sinkScanInspectedCount = sinkScanInspectedCount;
        this.sinkScanOmittedCount = sinkScanOmittedCount;
        this.loadGeometryStatus = loadGeometryStatus;
        this.samplingPolicy = samplingPolicy;
        this.loadGeometryUnavailableReason = loadGeometryUnavailableReason;
        this.sampledMetricsAreExact = sampledMetricsAreExact;
        this.sinkScanApiMaterializedFullList = sinkScanApiMaterializedFullList;
    }
}

final class CriticalNetReuseResult {
    final String topNetName;
    final int topNetPathCount;
    final int coveredSeedPathCount;
    final double topNetPathFraction;
    final int topNetFanout;
    final BBox topNetLoadBboxTiles;
    final int topNetLoadSpreadTiles;
    final String loadGeometryStatus;
    final int sinkScanLimit;
    final int sinkScanSourceCount;
    final int sinkScanInspectedCount;
    final int sinkScanOmittedCount;

    CriticalNetReuseResult(
        String topNetName,
        int topNetPathCount,
        int coveredSeedPathCount,
        double topNetPathFraction,
        int topNetFanout,
        BBox topNetLoadBboxTiles,
        int topNetLoadSpreadTiles,
        String loadGeometryStatus,
        int sinkScanLimit,
        int sinkScanSourceCount,
        int sinkScanInspectedCount,
        int sinkScanOmittedCount
    ) {
        this.topNetName = topNetName;
        this.topNetPathCount = topNetPathCount;
        this.coveredSeedPathCount = coveredSeedPathCount;
        this.topNetPathFraction = topNetPathFraction;
        this.topNetFanout = topNetFanout;
        this.topNetLoadBboxTiles = topNetLoadBboxTiles;
        this.topNetLoadSpreadTiles = topNetLoadSpreadTiles;
        this.loadGeometryStatus = loadGeometryStatus;
        this.sinkScanLimit = sinkScanLimit;
        this.sinkScanSourceCount = sinkScanSourceCount;
        this.sinkScanInspectedCount = sinkScanInspectedCount;
        this.sinkScanOmittedCount = sinkScanOmittedCount;
    }

    static CriticalNetReuseResult zero(int coveredSeedPathCount) {
        BBox bbox = new BBox();
        bbox.include(0, 0);
        return new CriticalNetReuseResult(
            "",
            0,
            coveredSeedPathCount,
            0.0,
            0,
            bbox,
            0,
            "no_repeated_resolved_net",
            0,
            0,
            0,
            0
        );
    }
}

final class GroupMapping {
    final GroupInput input;
    final Set<String> resolvedPinNames = new LinkedHashSet<>();
    final Set<String> resolvedCellNames = new LinkedHashSet<>();
    final Set<String> resolvedNetNames = new LinkedHashSet<>();
    final Set<String> siteNames = new LinkedHashSet<>();
    final Set<String> tileNames = new LinkedHashSet<>();
    final Set<String> netsWithPips = new LinkedHashSet<>();
    final Set<String> routeTileNames = new LinkedHashSet<>();
    final Set<String> routePipKeys = new LinkedHashSet<>();
    final Map<String, Cell> resolvedCellsByName = new LinkedHashMap<>();
    final Map<String, Net> resolvedNetsByName = new LinkedHashMap<>();
    final Map<String, SitePinInst> resolvedPinsByName = new LinkedHashMap<>();
    final List<Unresolved> unresolvedPins = new ArrayList<>();
    final List<Unresolved> unresolvedCells = new ArrayList<>();
    final List<Unresolved> unresolvedNets = new ArrayList<>();
    final RouteAvailability routeAvailability = new RouteAvailability();

    GroupMapping(GroupInput input) {
        this.input = input;
    }
}

final class GeometryResult {
    Coordinate launch;
    String launchUnavailableReason;
    Coordinate captureCentroid;
    String captureUnavailableReason;
    Double captureSpreadTiles;
    int captureEndpointPinCount;
    int resolvedCaptureEndpointPinCount;
    int unresolvedCaptureEndpointPinCount;
    Double sourceToCaptureDistanceTiles;
    Coordinate endpointMidpoint;
    BBox cellBbox;
    String cellBboxUnavailableReason;
    Coordinate interiorCentroid;
    String interiorUnavailableReason;
    LogicBalance logicBalance;
    String balanceUnavailableReason;
    int clockRegionSpan;
    ClbHeadroom clbHeadroom;
    EndpointMix endpointMix;
    final List<Diagnostic> diagnostics = new ArrayList<>();
}

final class Coordinate {
    final double x;
    final double y;

    Coordinate(double x, double y) {
        this.x = x;
        this.y = y;
    }

    static Coordinate centroid(List<Coordinate> coordinates) {
        double sumX = 0.0;
        double sumY = 0.0;
        for (Coordinate coordinate : coordinates) {
            sumX += coordinate.x;
            sumY += coordinate.y;
        }
        return new Coordinate(sumX / coordinates.size(), sumY / coordinates.size());
    }

    static Coordinate midpoint(Coordinate left, Coordinate right) {
        return new Coordinate((left.x + right.x) / 2.0, (left.y + right.y) / 2.0);
    }
}

final class CellCoordinate {
    final String cellName;
    final Coordinate coordinate;

    CellCoordinate(String cellName, Coordinate coordinate) {
        this.cellName = cellName;
        this.coordinate = coordinate;
    }
}

final class BBox {
    int xmin = Integer.MAX_VALUE;
    int xmax = Integer.MIN_VALUE;
    int ymin = Integer.MAX_VALUE;
    int ymax = Integer.MIN_VALUE;

    void include(Tile tile) {
        include(tile.getColumn(), tile.getRow());
    }

    void include(int x, int y) {
        xmin = Math.min(xmin, x);
        xmax = Math.max(xmax, x);
        ymin = Math.min(ymin, y);
        ymax = Math.max(ymax, y);
    }

    boolean hasAny() {
        return xmin <= xmax && ymin <= ymax;
    }

    boolean contains(Tile tile) {
        if (!hasAny()) {
            return false;
        }
        int x = tile.getColumn();
        int y = tile.getRow();
        return x >= xmin && x <= xmax && y >= ymin && y <= ymax;
    }

    boolean contains(Coordinate coordinate) {
        if (!hasAny()) {
            return false;
        }
        return coordinate.x >= xmin
            && coordinate.x <= xmax
            && coordinate.y >= ymin
            && coordinate.y <= ymax;
    }

    BBox expanded(int margin) {
        BBox expanded = new BBox();
        expanded.include(xmin - margin, ymin - margin);
        expanded.include(xmax + margin, ymax + margin);
        return expanded;
    }

    int areaTiles2() {
        if (!hasAny()) {
            return 0;
        }
        return (xmax - xmin + 1) * (ymax - ymin + 1);
    }

    BBox copy() {
        BBox copy = new BBox();
        copy.xmin = xmin;
        copy.xmax = xmax;
        copy.ymin = ymin;
        copy.ymax = ymax;
        return copy;
    }
}

final class LogicBalance {
    double alongLaunchToCaptureFraction;
    double perpendicularOffsetTiles;
    double sourceSideCellFraction;
    double sinkSideCellFraction;
}

final class ClbHeadroom {
    Double value;
    String unavailableReason;
    BBox expandedBbox;
    int expansionTiles;
    int availableClbLikeSites;
    int occupiedClbLikeSites;
}

final class EndpointMix {
    int clbCount;
    int bramCount;
    int dspCount;
    int uramCount;
    int classifiedEndpointCount;
    int unclassifiedEndpointCount;
    String unavailableReason = "no_classified_endpoint_cells";
}

final class FanoutAccumulator {
    final String netName;
    final Set<Integer> pathRanks = new LinkedHashSet<>();
    int representativePathRank = Integer.MAX_VALUE;
    int representativeNetIndex = Integer.MAX_VALUE;
    int sourceNetIndex = Integer.MAX_VALUE;
    String sourcePinName;
    boolean fromResolvedRouteBranch;

    FanoutAccumulator(String netName) {
        this.netName = netName;
    }

    int coverage() {
        if (!pathRanks.isEmpty()) {
            return pathRanks.size();
        }
        return 1;
    }

    int representativePathRankForSort() {
        return representativePathRank == Integer.MAX_VALUE ? Integer.MAX_VALUE : representativePathRank;
    }

    int representativeNetIndexForSort() {
        return representativeNetIndex == Integer.MAX_VALUE ? Integer.MAX_VALUE : representativeNetIndex;
    }

    int representativePathRankForDiagnostic() {
        return representativePathRank == Integer.MAX_VALUE ? -1 : representativePathRank;
    }

    int representativeNetIndexForDiagnostic() {
        return representativeNetIndex == Integer.MAX_VALUE ? -1 : representativeNetIndex;
    }
}

final class HotNetCandidate {
    static final Comparator<HotNetCandidate> ORDER =
        Comparator.comparingInt((HotNetCandidate candidate) -> candidate.accumulator.coverage())
            .reversed()
            .thenComparing(Comparator.comparingInt((HotNetCandidate candidate) -> candidate.fanout).reversed())
            .thenComparing(candidate -> candidate.accumulator.representativePathRankForSort())
            .thenComparing(candidate -> candidate.accumulator.representativeNetIndexForSort())
            .thenComparing(candidate -> candidate.accumulator.netName);

    final FanoutAccumulator accumulator;
    final Net net;
    final int fanout;

    HotNetCandidate(FanoutAccumulator accumulator, Net net, int fanout) {
        this.accumulator = accumulator;
        this.net = net;
        this.fanout = fanout;
    }
}

final class FanoutResult {
    final int highFanoutMin;
    final int hotNetEvaluationLimit;
    final int maxEmittedHotNets;
    final int maxHotNetSinkPins;
    final int diagnosticEmitLimit;
    int consideredNetCount;
    int consideredNonClockNetCount;
    int clockLikeNetCount;
    int hotNetCount;
    int hotNetCandidatesCount;
    int hotNetEvaluationCount;
    int hotNetOmittedBeforeSinkScanCount;
    int computedHotNetOmittedByEmitCapCount;
    int sinkScanExactHotNetCount;
    int sinkScanSampledHotNetCount;
    int sinkScanSkippedHotNetCount;
    int sinkScanUnavailableHotNetCount;
    int diagnosticsOmittedByCapCount;
    int maxFanout;
    double sinkClusterScoreMax;
    final List<HotNetEvidence> topHotNets = new ArrayList<>();
    final List<FanoutDiagnostic> diagnostics = new ArrayList<>();

    FanoutResult(
        int highFanoutMin,
        int hotNetEvaluationLimit,
        int maxEmittedHotNets,
        int maxHotNetSinkPins,
        int diagnosticEmitLimit
    ) {
        this.highFanoutMin = highFanoutMin;
        this.hotNetEvaluationLimit = hotNetEvaluationLimit;
        this.maxEmittedHotNets = maxEmittedHotNets;
        this.maxHotNetSinkPins = maxHotNetSinkPins;
        this.diagnosticEmitLimit = diagnosticEmitLimit;
    }

    void recordHotNetEvidence(HotNetEvidence evidence) {
        switch (evidence.loadGeometryStatus) {
            case "exact":
                sinkScanExactHotNetCount++;
                break;
            case "sampled":
                sinkScanSampledHotNetCount++;
                break;
            case "skipped_due_to_fanout":
                sinkScanSkippedHotNetCount++;
                break;
            default:
                sinkScanUnavailableHotNetCount++;
                break;
        }
    }

    void addDiagnostic(FanoutDiagnostic diagnostic) {
        if (diagnostics.size() < diagnosticEmitLimit) {
            diagnostics.add(diagnostic);
        } else {
            diagnosticsOmittedByCapCount++;
        }
    }

    boolean evaluationLimited() {
        return hotNetOmittedBeforeSinkScanCount > 0;
    }

    boolean sinkScanLimited() {
        return sinkScanSampledHotNetCount > 0 || sinkScanSkippedHotNetCount > 0;
    }

    boolean sourceLimited() {
        return evaluationLimited()
            || sinkScanLimited()
            || computedHotNetOmittedByEmitCapCount > 0
            || diagnosticsOmittedByCapCount > 0;
    }

    String status() {
        if (evaluationLimited() && sinkScanLimited()) {
            return "evaluation_and_sink_scan_limited";
        }
        if (evaluationLimited()) {
            return "evaluation_limited";
        }
        if (sinkScanLimited()) {
            return "sink_scan_limited";
        }
        if (computedHotNetOmittedByEmitCapCount > 0) {
            return "emit_cap_limited";
        }
        if (diagnosticsOmittedByCapCount > 0) {
            return "diagnostic_cap_limited";
        }
        return "complete";
    }

    String sinkClusterScoreMaxStatus() {
        if (topHotNets.isEmpty()) {
            return "unavailable";
        }
        if (sinkScanSampledHotNetCount > 0 || sinkScanSkippedHotNetCount > 0) {
            return "sampled";
        }
        if (sinkScanUnavailableHotNetCount > 0) {
            return "partial";
        }
        return "exact";
    }

    String sinkClusterScoreMaxReason() {
        String status = sinkClusterScoreMaxStatus();
        if ("unavailable".equals(status)) {
            return "no_emitted_hot_nets";
        }
        if ("sampled".equals(status)) {
            return "one_or_more_evaluated_hot_nets_sampled";
        }
        if ("partial".equals(status)) {
            return "one_or_more_evaluated_hot_nets_unavailable";
        }
        return "";
    }
}

final class HotNetEvidence {
    final String netName;
    final int fanout;
    final int criticalGroupCoverage;
    final BBox loadBbox;
    final Integer loadBboxAreaTiles2;
    final Coordinate loadCentroid;
    final String loadGeometryUnavailableReason;
    final String driverTileKey;
    final Double driverToLoadCentroidDistanceTiles;
    final String driverDistanceUnavailableReason;
    final double sinkClusterScore;
    final int resolvedLoadTileCount;
    final int unresolvedLoadPinCount;
    final boolean fromResolvedRouteBranch;
    final String driverSourcePinName;
    final String loadGeometryStatus;
    final int sinkScanLimit;
    final int sinkScanSourceCount;
    final int sinkScanInspectedCount;
    final int sinkScanOmittedCount;
    final String samplingPolicy;
    final boolean sampledMetricsAreExact;
    final boolean sinkScanApiMaterializedFullList;

    HotNetEvidence(
        String netName,
        int fanout,
        int criticalGroupCoverage,
        BBox loadBbox,
        Integer loadBboxAreaTiles2,
        Coordinate loadCentroid,
        String loadGeometryUnavailableReason,
        String driverTileKey,
        Double driverToLoadCentroidDistanceTiles,
        String driverDistanceUnavailableReason,
        double sinkClusterScore,
        int resolvedLoadTileCount,
        int unresolvedLoadPinCount,
        boolean fromResolvedRouteBranch,
        String driverSourcePinName,
        String loadGeometryStatus,
        int sinkScanLimit,
        int sinkScanSourceCount,
        int sinkScanInspectedCount,
        int sinkScanOmittedCount,
        String samplingPolicy,
        boolean sampledMetricsAreExact,
        boolean sinkScanApiMaterializedFullList
    ) {
        this.netName = netName;
        this.fanout = fanout;
        this.criticalGroupCoverage = criticalGroupCoverage;
        this.loadBbox = loadBbox;
        this.loadBboxAreaTiles2 = loadBboxAreaTiles2;
        this.loadCentroid = loadCentroid;
        this.loadGeometryUnavailableReason = loadGeometryUnavailableReason;
        this.driverTileKey = driverTileKey;
        this.driverToLoadCentroidDistanceTiles = driverToLoadCentroidDistanceTiles;
        this.driverDistanceUnavailableReason = driverDistanceUnavailableReason;
        this.sinkClusterScore = sinkClusterScore;
        this.resolvedLoadTileCount = resolvedLoadTileCount;
        this.unresolvedLoadPinCount = unresolvedLoadPinCount;
        this.fromResolvedRouteBranch = fromResolvedRouteBranch;
        this.driverSourcePinName = driverSourcePinName;
        this.loadGeometryStatus = loadGeometryStatus;
        this.sinkScanLimit = sinkScanLimit;
        this.sinkScanSourceCount = sinkScanSourceCount;
        this.sinkScanInspectedCount = sinkScanInspectedCount;
        this.sinkScanOmittedCount = sinkScanOmittedCount;
        this.samplingPolicy = samplingPolicy;
        this.sampledMetricsAreExact = sampledMetricsAreExact;
        this.sinkScanApiMaterializedFullList = sinkScanApiMaterializedFullList;
    }

    int loadBboxAreaForSort() {
        return loadBboxAreaTiles2 == null ? -1 : loadBboxAreaTiles2;
    }
}

final class SinkPoint {
    static final Comparator<SinkPoint> ORDER =
        Comparator.comparingInt((SinkPoint point) -> point.x)
            .thenComparingInt(point -> point.y);

    final int x;
    final int y;

    SinkPoint(int x, int y) {
        this.x = x;
        this.y = y;
    }

    int distanceTo(SinkPoint other) {
        return Math.abs(x - other.x) + Math.abs(y - other.y);
    }
}

final class FanoutDiagnostic {
    final String candidateGroupId;
    final String netName;
    final String reason;
    final boolean omittedFromSnapshot;
    final int fanout;
    final int criticalGroupCoverage;
    final int representativePathRank;
    final int representativeNetIndex;
    final int sinkScanLimit;
    final int sinkScanSourceCount;
    final int sinkScanInspectedCount;
    final int sinkScanOmittedCount;

    FanoutDiagnostic(String candidateGroupId, String netName, String reason) {
        this(
            candidateGroupId,
            netName,
            reason,
            false,
            -1,
            -1,
            -1,
            -1,
            -1,
            -1,
            -1,
            -1
        );
    }

    FanoutDiagnostic(
        String candidateGroupId,
        String netName,
        String reason,
        boolean omittedFromSnapshot,
        int fanout,
        int criticalGroupCoverage,
        int representativePathRank,
        int representativeNetIndex,
        int sinkScanLimit,
        int sinkScanSourceCount,
        int sinkScanInspectedCount,
        int sinkScanOmittedCount
    ) {
        this.candidateGroupId = candidateGroupId;
        this.netName = netName;
        this.reason = reason;
        this.omittedFromSnapshot = omittedFromSnapshot;
        this.fanout = fanout;
        this.criticalGroupCoverage = criticalGroupCoverage;
        this.representativePathRank = representativePathRank;
        this.representativeNetIndex = representativeNetIndex;
        this.sinkScanLimit = sinkScanLimit;
        this.sinkScanSourceCount = sinkScanSourceCount;
        this.sinkScanInspectedCount = sinkScanInspectedCount;
        this.sinkScanOmittedCount = sinkScanOmittedCount;
    }
}

final class RoutePressureSummary {
    String groupId = "";
    BBox routeUtilizationBBox = null;
    long availablePipCount;
    long usedPipCount;
    double usedPipFraction;
    int uniqueRoutedNetCount;
    int windowWidth = DEFAULT_ROUTE_PRESSURE_WINDOW_WIDTH;
    int windowHeight = DEFAULT_ROUTE_PRESSURE_WINDOW_HEIGHT;
    int windowCount;
    double windowUsedPipFractionMin;
    double windowUsedPipFractionMedian;
    double windowUsedPipFractionP90;
    double windowUsedPipFractionMax;
}

final class WorstPathRouteResult {
    final String seedPathId;
    final int pathRank;
    int branchObservationCount;
    int resolvedBranchCount;
    int routePipCount;
    int routeTileCount;
    int routedLengthTiles;
    double detourRatio = 1.0;
    int maxBranchFanout;
    final List<RouteBranchDiagnostic> diagnostics = new ArrayList<>();

    WorstPathRouteResult(String seedPathId, int pathRank) {
        this.seedPathId = seedPathId;
        this.pathRank = pathRank;
    }
}

final class WindowKey {
    final int xmin;
    final int ymin;

    WindowKey(int xmin, int ymin) {
        this.xmin = xmin;
        this.ymin = ymin;
    }

    @Override
    public boolean equals(Object obj) {
        if (!(obj instanceof WindowKey)) {
            return false;
        }
        WindowKey other = (WindowKey) obj;
        return xmin == other.xmin && ymin == other.ymin;
    }

    @Override
    public int hashCode() {
        return 31 * xmin + ymin;
    }
}

final class PressureWindowAccumulator {
    final WindowKey key;
    long availablePips;
    long usedPips;

    PressureWindowAccumulator(WindowKey key) {
        this.key = key;
    }
}

final class OverlapResult {
    int totalGroupRoutePipsConsidered;
    int totalWorstPathRoutePipsConsidered;
    int resolvedCellCoordinateCount;
    int maxOverlapRegionsPerGroup = DEFAULT_MAX_OVERLAP_REGIONS_PER_GROUP;
    String worstPathRoutePipSetSource = "unavailable";
    final List<OverlapDiagnostic> diagnostics = new ArrayList<>();
}

final class PressureOverlapRegion {
    final String regionId;
    final int pathGroupPipsInsideRegion;
    final double fractionWorstPathPipsInside;

    PressureOverlapRegion(
        String regionId,
        int pathGroupPipsInsideRegion,
        double fractionWorstPathPipsInside
    ) {
        this.regionId = regionId;
        this.pathGroupPipsInsideRegion = pathGroupPipsInsideRegion;
        this.fractionWorstPathPipsInside = fractionWorstPathPipsInside;
    }
}

final class OverlapDiagnostic {
    final String candidateGroupId;
    final String field;
    final String reason;

    OverlapDiagnostic(String candidateGroupId, String field, String reason) {
        this.candidateGroupId = candidateGroupId;
        this.field = field;
        this.reason = reason;
    }
}

final class RouteAvailability {
    int netsWithPhysicalNet;
    int netsMissingPhysicalNet;
    int netsWithPips;
    int netsWithoutPips;
    int uniqueRouteTileCount;
    int uniqueRoutePipCount;
}

final class RouteBranchObservation {
    final String netName;
    final String sourcePinName;
    final String sinkPinName;
    final int pathRank;
    final int netIndex;

    RouteBranchObservation(
        String netName,
        String sourcePinName,
        String sinkPinName,
        int pathRank,
        int netIndex
    ) {
        if (pathRank < 1) {
            throw new IllegalArgumentException("route branch path_rank must be positive");
        }
        if (netIndex < 0) {
            throw new IllegalArgumentException("route branch net_index must be non-negative");
        }
        this.netName = netName;
        this.sourcePinName = sourcePinName;
        this.sinkPinName = sinkPinName;
        this.pathRank = pathRank;
        this.netIndex = netIndex;
    }
}

final class BranchKey {
    final String netName;
    final String sourcePinName;
    final String sinkPinName;

    BranchKey(String netName, String sourcePinName, String sinkPinName) {
        this.netName = netName;
        this.sourcePinName = sourcePinName;
        this.sinkPinName = sinkPinName;
    }

    @Override
    public boolean equals(Object obj) {
        if (!(obj instanceof BranchKey)) {
            return false;
        }
        BranchKey other = (BranchKey) obj;
        return netName.equals(other.netName)
            && sourcePinName.equals(other.sourcePinName)
            && sinkPinName.equals(other.sinkPinName);
    }

    @Override
    public int hashCode() {
        int result = netName.hashCode();
        result = 31 * result + sourcePinName.hashCode();
        result = 31 * result + sinkPinName.hashCode();
        return result;
    }
}

final class BranchAccumulator {
    final BranchKey key;
    int appearsInPathCount;
    int representativePathRank = Integer.MAX_VALUE;
    int representativeNetIndex = Integer.MAX_VALUE;

    BranchAccumulator(BranchKey key) {
        this.key = key;
    }
}

final class RouteBranchResult {
    int branchCandidateCount;
    int candidateEvaluationLimit;
    int candidateEvaluationCount;
    int candidateOmittedBeforeEvaluationCount;
    int evaluatedUnavailableCount;
    int computedBranchCount;
    int computedBranchOmittedByEmitCapCount;
    int maxEmittedBranches;
    int diagnosticEmitLimit;
    int diagnosticsOmittedByCapCount;
    int maxNetPipsForBranchGeometry;
    int maxBranchWalkPips;
    int partialRouteGeometryBranchCount;
    int netPipLimitedBranchCount;
    int branchWalkLimitedBranchCount;
    final List<RouteBranchEvidence> branches = new ArrayList<>();
    final List<RouteBranchGeometryFallback> geometryFallbacks = new ArrayList<>();
    final List<RouteBranchDiagnostic> diagnostics = new ArrayList<>();

    boolean evaluationLimited() {
        return candidateOmittedBeforeEvaluationCount > 0;
    }

    int fullRouteGeometryBranchCount() {
        return computedBranchCount;
    }

    int routeGeometryUnavailableBranchCount() {
        return evaluatedUnavailableCount;
    }

    boolean routeGeometryLimited() {
        return partialRouteGeometryBranchCount > 0;
    }

    void addDiagnostic(RouteBranchDiagnostic diagnostic) {
        if (diagnostic == null) {
            return;
        }
        if (diagnostics.size() < diagnosticEmitLimit) {
            diagnostics.add(diagnostic);
        } else {
            diagnosticsOmittedByCapCount++;
        }
    }

    boolean sourceLimited() {
        return evaluationLimited()
            || computedBranchOmittedByEmitCapCount > 0
            || routeGeometryLimited()
            || diagnosticsOmittedByCapCount > 0;
    }

    String status() {
        if (evaluationLimited() && routeGeometryLimited()) {
            return "evaluation_and_route_geometry_limited";
        }
        if (evaluationLimited()) {
            return "evaluation_limited";
        }
        if (routeGeometryLimited()) {
            return "route_geometry_limited";
        }
        if (computedBranchOmittedByEmitCapCount > 0) {
            return "emit_cap_limited";
        }
        if (diagnosticsOmittedByCapCount > 0) {
            return "diagnostic_cap_limited";
        }
        return "complete";
    }
}

final class RouteBranchEvidence {
    int branchIndex;
    final String netName;
    final String sourcePinName;
    final String sinkPinName;
    final int fanout;
    final int appearsInPathCount;
    final int representativePathRank;
    final int representativeNetIndex;
    final int routedLengthTiles;
    final int directDistanceTiles;
    final double detourRatio;
    final List<String> routeTileKeys;
    final List<String> routePipKeys;
    final Map<String, Coordinate> routePipCoordinatesByKey;
    final boolean clockLike;
    final String sourcePinResolutionMode;
    final String sinkPinResolutionMode;
    final String routeGeometryStatus;
    final String routeGeometryComputed;
    final int netPipCount;
    final int maxNetPipsForBranchGeometry;
    final int maxBranchWalkPips;

    RouteBranchEvidence(
        String netName,
        String sourcePinName,
        String sinkPinName,
        int fanout,
        int appearsInPathCount,
        int representativePathRank,
        int representativeNetIndex,
        int routedLengthTiles,
        int directDistanceTiles,
        double detourRatio,
        List<String> routeTileKeys,
        List<String> routePipKeys,
        Map<String, Coordinate> routePipCoordinatesByKey,
        boolean clockLike,
        String sourcePinResolutionMode,
        String sinkPinResolutionMode,
        String routeGeometryStatus,
        String routeGeometryComputed,
        int netPipCount,
        int maxNetPipsForBranchGeometry,
        int maxBranchWalkPips
    ) {
        this.netName = netName;
        this.sourcePinName = sourcePinName;
        this.sinkPinName = sinkPinName;
        this.fanout = fanout;
        this.appearsInPathCount = appearsInPathCount;
        this.representativePathRank = representativePathRank;
        this.representativeNetIndex = representativeNetIndex;
        this.routedLengthTiles = routedLengthTiles;
        this.directDistanceTiles = directDistanceTiles;
        this.detourRatio = detourRatio;
        this.routeTileKeys = routeTileKeys;
        this.routePipKeys = routePipKeys;
        this.routePipCoordinatesByKey = routePipCoordinatesByKey;
        this.clockLike = clockLike;
        this.sourcePinResolutionMode = sourcePinResolutionMode;
        this.sinkPinResolutionMode = sinkPinResolutionMode;
        this.routeGeometryStatus = routeGeometryStatus;
        this.routeGeometryComputed = routeGeometryComputed;
        this.netPipCount = netPipCount;
        this.maxNetPipsForBranchGeometry = maxNetPipsForBranchGeometry;
        this.maxBranchWalkPips = maxBranchWalkPips;
    }
}

final class RouteBranchGeometryFallback {
    final String netName;
    final String sourcePinName;
    final String sinkPinName;
    final int fanout;
    final int appearsInPathCount;
    final int representativePathRank;
    final int representativeNetIndex;
    final int directDistanceTiles;
    final List<String> endpointTileKeys;
    final boolean clockLike;
    final String sourcePinResolutionMode;
    final String sinkPinResolutionMode;
    final int netPipCount;
    final int maxNetPipsForBranchGeometry;
    final int maxBranchWalkPips;
    final int visitedWalkPipCount;
    final String routeGeometryStatus;
    final String routeGeometryComputed = "partial";
    final String reason;

    RouteBranchGeometryFallback(
        String netName,
        String sourcePinName,
        String sinkPinName,
        int fanout,
        int appearsInPathCount,
        int representativePathRank,
        int representativeNetIndex,
        int directDistanceTiles,
        List<String> endpointTileKeys,
        boolean clockLike,
        String sourcePinResolutionMode,
        String sinkPinResolutionMode,
        int netPipCount,
        int maxNetPipsForBranchGeometry,
        int maxBranchWalkPips,
        int visitedWalkPipCount,
        String routeGeometryStatus,
        String reason
    ) {
        this.netName = netName;
        this.sourcePinName = sourcePinName;
        this.sinkPinName = sinkPinName;
        this.fanout = fanout;
        this.appearsInPathCount = appearsInPathCount;
        this.representativePathRank = representativePathRank;
        this.representativeNetIndex = representativeNetIndex;
        this.directDistanceTiles = directDistanceTiles;
        this.endpointTileKeys = endpointTileKeys;
        this.clockLike = clockLike;
        this.sourcePinResolutionMode = sourcePinResolutionMode;
        this.sinkPinResolutionMode = sinkPinResolutionMode;
        this.netPipCount = netPipCount;
        this.maxNetPipsForBranchGeometry = maxNetPipsForBranchGeometry;
        this.maxBranchWalkPips = maxBranchWalkPips;
        this.visitedWalkPipCount = visitedWalkPipCount;
        this.routeGeometryStatus = routeGeometryStatus;
        this.reason = reason;
    }
}

final class RouteBranchDiagnostic {
    final String candidateGroupId;
    final String netName;
    final String sourcePinName;
    final String sinkPinName;
    final String reason;
    final boolean omittedFromSnapshot;
    final int appearsInPathCount;
    final int representativePathRank;
    final int representativeNetIndex;
    final int netPipCount;
    final int maxNetPipsForBranchGeometry;
    final int maxBranchWalkPips;
    final int visitedWalkPipCount;

    RouteBranchDiagnostic(
        String candidateGroupId,
        String netName,
        String sourcePinName,
        String sinkPinName,
        String reason,
        boolean omittedFromSnapshot,
        int appearsInPathCount,
        int representativePathRank,
        int representativeNetIndex
    ) {
        this(
            candidateGroupId,
            netName,
            sourcePinName,
            sinkPinName,
            reason,
            omittedFromSnapshot,
            appearsInPathCount,
            representativePathRank,
            representativeNetIndex,
            -1,
            -1,
            -1,
            -1
        );
    }

    RouteBranchDiagnostic(
        String candidateGroupId,
        String netName,
        String sourcePinName,
        String sinkPinName,
        String reason,
        boolean omittedFromSnapshot,
        int appearsInPathCount,
        int representativePathRank,
        int representativeNetIndex,
        int netPipCount,
        int maxNetPipsForBranchGeometry,
        int maxBranchWalkPips,
        int visitedWalkPipCount
    ) {
        this.candidateGroupId = candidateGroupId;
        this.netName = netName;
        this.sourcePinName = sourcePinName;
        this.sinkPinName = sinkPinName;
        this.reason = reason;
        this.omittedFromSnapshot = omittedFromSnapshot;
        this.appearsInPathCount = appearsInPathCount;
        this.representativePathRank = representativePathRank;
        this.representativeNetIndex = representativeNetIndex;
        this.netPipCount = netPipCount;
        this.maxNetPipsForBranchGeometry = maxNetPipsForBranchGeometry;
        this.maxBranchWalkPips = maxBranchWalkPips;
        this.visitedWalkPipCount = visitedWalkPipCount;
    }
}

final class RouteBranchComputation {
    final RouteBranchEvidence evidence;
    final RouteBranchGeometryFallback fallback;
    final RouteBranchDiagnostic diagnostic;

    RouteBranchComputation(
        RouteBranchEvidence evidence,
        RouteBranchGeometryFallback fallback,
        RouteBranchDiagnostic diagnostic
    ) {
        this.evidence = evidence;
        this.fallback = fallback;
        this.diagnostic = diagnostic;
    }

    static RouteBranchComputation evidence(RouteBranchEvidence evidence) {
        return new RouteBranchComputation(evidence, null, null);
    }

    static RouteBranchComputation diagnostic(RouteBranchDiagnostic diagnostic) {
        return new RouteBranchComputation(null, null, diagnostic);
    }

    static RouteBranchComputation fallback(
        RouteBranchGeometryFallback fallback,
        RouteBranchDiagnostic diagnostic
    ) {
        return new RouteBranchComputation(null, fallback, diagnostic);
    }
}

final class RoutePinResolution {
    final SitePinInst sitePin;
    final String reason;
    final String mode;

    RoutePinResolution(SitePinInst sitePin, String reason, String mode) {
        this.sitePin = sitePin;
        this.reason = reason;
        this.mode = mode;
    }
}

final class UniquePinResolution {
    final SitePinInst sitePin;
    final String reason;

    UniquePinResolution(SitePinInst sitePin, String reason) {
        this.sitePin = sitePin;
        this.reason = reason;
    }
}

final class BranchWalk {
    final List<PIP> pips;
    final List<Node> nodes;
    final int routedPathLength;
    final boolean limited;
    final String reason;

    BranchWalk(
        List<PIP> pips,
        List<Node> nodes,
        int routedPathLength,
        boolean limited,
        String reason
    ) {
        this.pips = pips;
        this.nodes = nodes;
        this.routedPathLength = routedPathLength;
        this.limited = limited;
        this.reason = reason;
    }

    static BranchWalk full(List<PIP> pips, List<Node> nodes, int routedPathLength) {
        return new BranchWalk(pips, nodes, routedPathLength, false, "");
    }

    static BranchWalk limited(
        List<PIP> pips,
        List<Node> nodes,
        int routedPathLength,
        String reason
    ) {
        return new BranchWalk(pips, nodes, routedPathLength, true, reason);
    }
}

final class Unresolved {
    final String name;
    final String reason;

    Unresolved(String name, String reason) {
        this.name = name;
        this.reason = reason;
    }
}

final class PinResolution {
    final SitePinInst sitePin;
    final String reason;

    PinResolution(SitePinInst sitePin, String reason) {
        this.sitePin = sitePin;
        this.reason = reason;
    }
}

final class Diagnostic {
    final String field;
    final String reason;

    Diagnostic(String field, String reason) {
        this.field = field;
        this.reason = reason;
    }
}

final class Summary {
    int groupsWithUnresolvedObjects;
    int totalUnresolvedPins;
    int totalUnresolvedCells;
    int totalUnresolvedNets;
}
