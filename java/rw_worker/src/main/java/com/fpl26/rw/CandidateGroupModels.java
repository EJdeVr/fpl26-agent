package com.fpl26.rw;

import static com.fpl26.rw.CandidateGroupConstants.*;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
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
    static final String ENRICHMENT_SCHEMA_VERSION = "rapidwright_enrichment_v1";
    static final String GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER =
        "critical_path_branch_cluster";
    static final String GROUP_KIND_EXACT_SEED_BOUNDARY = "exact_seed_boundary";
    static final String SOURCE = "RapidWright routed DCP";
    static final String FANOUT_SOURCE = "RapidWright netlist/connectivity";
    static final String VIVADO_CONGESTION_SOURCE =
        "report_design_analysis -congestion";
    static final String VIVADO_CONGESTION_DEFINITION =
        "Vivado-reported congestion area; level is tool-reported square side length, not low/medium/high.";
    static final String ROUTE_PRESSURE_SOURCE = "routed_dcp";
    static final String ROUTE_PRESSURE_DEFINITION =
        "Post-route routed-resource usage proxy; not Vivado congestion.";
    static final String ROUTE_PRESSURE_SCOPE = "full_routed_dcp";
    static final String ROUTE_PRESSURE_MODE = "full_design";
    static final String ROUTE_PRESSURE_SCOPE_PATH_GROUP = "path_group_region";
    static final String ROUTE_PRESSURE_MODE_PATH_GROUP = "path_group_region";
    static final String VIVADO_OVERLAP_SOURCE =
        "overlap with vivado_congestion_summary areas";
    static final String ROUTE_PRESSURE_OVERLAP_SOURCE =
        "overlap with RapidWright pressure windows";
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
    final VivadoCongestionSummary vivadoCongestionSummary;
    final java.util.List<GroupInput> groups;

    CandidateGroupRequest(
        java.nio.file.Path checkpointPath,
        long expectedByteCount,
        String expectedSha256,
        boolean mappingOnly,
        String targetClock,
        int highFanoutMin,
        EnrichmentOptions options,
        VivadoCongestionSummary vivadoCongestionSummary,
        java.util.List<GroupInput> groups
    ) {
        this.checkpointPath = checkpointPath;
        this.expectedByteCount = expectedByteCount;
        this.expectedSha256 = expectedSha256;
        this.mappingOnly = mappingOnly;
        this.targetClock = targetClock;
        this.highFanoutMin = highFanoutMin;
        this.options = options;
        this.vivadoCongestionSummary = vivadoCongestionSummary;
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
    final java.util.List<RouteBranchResult> routeBranchResults;
    final java.util.List<FanoutResult> fanoutResults;
    final java.util.List<OverlapResult> overlapResults;

    CandidateGroupEnrichmentResult(
        java.util.List<GeometryResult> geometries,
        java.util.List<RouteBranchResult> routeBranchResults,
        java.util.List<FanoutResult> fanoutResults,
        java.util.List<OverlapResult> overlapResults
    ) {
        this.geometries = geometries;
        this.routeBranchResults = routeBranchResults;
        this.fanoutResults = fanoutResults;
        this.overlapResults = overlapResults;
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
    final String matchAnchorJson;
    final String emitThroughJson;
    final String generatedGroupPathTcl;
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
        String matchAnchorJson,
        String emitThroughJson,
        String generatedGroupPathTcl,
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
        this.matchAnchorJson = matchAnchorJson;
        this.emitThroughJson = emitThroughJson;
        this.generatedGroupPathTcl = generatedGroupPathTcl;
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

final class VivadoCongestionSummary {
    final boolean collected;
    final String reason;
    final String stage;
    final List<VivadoCongestionArea> areas;

    VivadoCongestionSummary(
        boolean collected,
        String reason,
        String stage,
        List<VivadoCongestionArea> areas
    ) {
        this.collected = collected;
        this.reason = reason;
        this.stage = stage;
        this.areas = areas;
    }

    static VivadoCongestionSummary notCollected(String reason) {
        return new VivadoCongestionSummary(
            false,
            reason == null || reason.isBlank() ? "not_collected" : reason,
            "",
            Collections.emptyList()
        );
    }
}

final class VivadoCongestionArea {
    final String areaId;
    final int level;
    final String direction;
    final BBox bbox;
    final Double routingUtilizationPercent;

    VivadoCongestionArea(
        String areaId,
        int level,
        String direction,
        BBox bbox,
        Double routingUtilizationPercent
    ) {
        this.areaId = areaId;
        this.level = level;
        this.direction = direction;
        this.bbox = bbox;
        this.routingUtilizationPercent = routingUtilizationPercent;
    }
}

final class RoutePressureSummary {
    boolean computed;
    String reason;
    String scope = ROUTE_PRESSURE_SCOPE;
    String mode = ROUTE_PRESSURE_MODE;
    String status = "unavailable";
    String cacheStatus = "computed";
    String cacheLookupStatus = "miss";
    boolean cacheReused;
    RoutePressureCacheKey cacheKey = RoutePressureCacheKey.unset();
    int totalNetsVisited;
    int routedNetsWithPips;
    int routedPipsConsidered;
    int skippedPipsWithoutTile;
    int candidateWindowCount;
    int windowWidth = DEFAULT_ROUTE_PRESSURE_WINDOW_WIDTH;
    int windowHeight = DEFAULT_ROUTE_PRESSURE_WINDOW_HEIGHT;
    int maxRegions = DEFAULT_MAX_ROUTE_PRESSURE_REGIONS;
    String groupId = "";
    BBox regionBBox = null;
    BBox expandedBBox = null;
    int expansionTiles = 0;
    final List<PressureRegion> topRegions = new ArrayList<>();

    RoutePressureSummary copyForCacheStorage() {
        RoutePressureSummary copy = copy();
        copy.cacheStatus = "computed";
        copy.cacheLookupStatus = "miss";
        copy.cacheReused = false;
        copy.status = copy.computed ? "computed" : "unavailable";
        return copy;
    }

    RoutePressureSummary copyForCacheHit() {
        RoutePressureSummary copy = copy();
        copy.cacheStatus = "hit";
        copy.cacheLookupStatus = "hit";
        copy.cacheReused = true;
        copy.status = copy.computed ? "cache_reused" : "cache_reused_unavailable";
        return copy;
    }

    RoutePressureSummary copy() {
        RoutePressureSummary copy = new RoutePressureSummary();
        copy.computed = computed;
        copy.reason = reason;
        copy.scope = scope;
        copy.mode = mode;
        copy.status = status;
        copy.cacheStatus = cacheStatus;
        copy.cacheLookupStatus = cacheLookupStatus;
        copy.cacheReused = cacheReused;
        copy.cacheKey = cacheKey;
        copy.totalNetsVisited = totalNetsVisited;
        copy.routedNetsWithPips = routedNetsWithPips;
        copy.routedPipsConsidered = routedPipsConsidered;
        copy.skippedPipsWithoutTile = skippedPipsWithoutTile;
        copy.candidateWindowCount = candidateWindowCount;
        copy.windowWidth = windowWidth;
        copy.windowHeight = windowHeight;
        copy.maxRegions = maxRegions;
        copy.groupId = groupId;
        copy.regionBBox = copyBBox(regionBBox);
        copy.expandedBBox = copyBBox(expandedBBox);
        copy.expansionTiles = expansionTiles;
        for (PressureRegion region : topRegions) {
            copy.topRegions.add(region.copy());
        }
        return copy;
    }

    private static BBox copyBBox(BBox bbox) {
        if (bbox == null) {
            return null;
        }
        BBox copy = new BBox();
        if (bbox.hasAny()) {
            copy.include(bbox.xmin, bbox.ymin);
            copy.include(bbox.xmax, bbox.ymax);
        }
        return copy;
    }
}

final class RoutePressureCacheKey {
    final String checkpointPath;
    final long byteCount;
    final String sha256;
    final int windowWidth;
    final int windowHeight;
    final int maxRegions;
    final String mode;
    final String scopeKey;

    RoutePressureCacheKey(
        String checkpointPath,
        long byteCount,
        String sha256,
        int windowWidth,
        int windowHeight,
        int maxRegions,
        String mode,
        String scopeKey
    ) {
        this.checkpointPath = checkpointPath;
        this.byteCount = byteCount;
        this.sha256 = sha256;
        this.windowWidth = windowWidth;
        this.windowHeight = windowHeight;
        this.maxRegions = maxRegions;
        this.mode = mode;
        this.scopeKey = scopeKey;
    }

    static RoutePressureCacheKey unset() {
        return new RoutePressureCacheKey(
            "unavailable",
            0L,
            "0000000000000000000000000000000000000000000000000000000000000000",
            DEFAULT_ROUTE_PRESSURE_WINDOW_WIDTH,
            DEFAULT_ROUTE_PRESSURE_WINDOW_HEIGHT,
            DEFAULT_MAX_ROUTE_PRESSURE_REGIONS,
            ROUTE_PRESSURE_MODE,
            "full_design"
        );
    }

    @Override
    public boolean equals(Object obj) {
        if (!(obj instanceof RoutePressureCacheKey)) {
            return false;
        }
        RoutePressureCacheKey other = (RoutePressureCacheKey) obj;
        return checkpointPath.equals(other.checkpointPath)
            && byteCount == other.byteCount
            && sha256.equals(other.sha256)
            && windowWidth == other.windowWidth
            && windowHeight == other.windowHeight
            && maxRegions == other.maxRegions
            && mode.equals(other.mode)
            && scopeKey.equals(other.scopeKey);
    }

    @Override
    public int hashCode() {
        int result = checkpointPath.hashCode();
        result = (31 * result) + Long.hashCode(byteCount);
        result = (31 * result) + sha256.hashCode();
        result = (31 * result) + windowWidth;
        result = (31 * result) + windowHeight;
        result = (31 * result) + maxRegions;
        result = (31 * result) + mode.hashCode();
        result = (31 * result) + scopeKey.hashCode();
        return result;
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
    int usedPips;
    final Set<String> netNames = new HashSet<>();

    PressureWindowAccumulator(WindowKey key) {
        this.key = key;
    }
}

final class PressureRegion {
    final String regionId;
    final BBox bbox;
    final int usedPipsInWindow;
    final int uniqueNetsCrossingWindow;

    PressureRegion(
        String regionId,
        BBox bbox,
        int usedPipsInWindow,
        int uniqueNetsCrossingWindow
    ) {
        this.regionId = regionId;
        this.bbox = bbox;
        this.usedPipsInWindow = usedPipsInWindow;
        this.uniqueNetsCrossingWindow = uniqueNetsCrossingWindow;
    }

    PressureRegion copy() {
        return new PressureRegion(
            regionId,
            bbox.copy(),
            usedPipsInWindow,
            uniqueNetsCrossingWindow
        );
    }
}

final class OverlapResult {
    boolean vivadoCollected;
    String vivadoReason;
    int totalGroupRoutePipsConsidered;
    int totalWorstPathRoutePipsConsidered;
    int resolvedCellCoordinateCount;
    int maxOverlapRegionsPerGroup = DEFAULT_MAX_OVERLAP_REGIONS_PER_GROUP;
    String worstPathRoutePipSetSource = "unavailable";
    final List<VivadoOverlapArea> vivadoAreas = new ArrayList<>();
    final List<OverlapDiagnostic> diagnostics = new ArrayList<>();
}

final class VivadoOverlapArea {
    final String areaId;
    final int level;
    final String direction;
    final double fractionRoutePipsInside;
    final int numPathCellsInside;
    final int numPathRoutePipsInside;

    VivadoOverlapArea(
        String areaId,
        int level,
        String direction,
        double fractionRoutePipsInside,
        int numPathCellsInside,
        int numPathRoutePipsInside
    ) {
        this.areaId = areaId;
        this.level = level;
        this.direction = direction;
        this.fractionRoutePipsInside = fractionRoutePipsInside;
        this.numPathCellsInside = numPathCellsInside;
        this.numPathRoutePipsInside = numPathRoutePipsInside;
    }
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

final class BranchStep {
    final Node upstreamNode;
    final PIP pip;

    BranchStep(Node upstreamNode, PIP pip) {
        this.upstreamNode = upstreamNode;
        this.pip = pip;
    }
}

final class RoutedNetGraph {
    final Map<Node, BranchStep> upstreamByDownstream;
    final boolean ambiguous;

    RoutedNetGraph(Net net) {
        Map<Node, BranchStep> steps = new HashMap<>();
        boolean hasAmbiguousStep = false;
        for (PIP pip : net.getPIPs()) {
            Node upstreamNode = pip.isReversed() ? pip.getEndNode() : pip.getStartNode();
            Node downstreamNode = pip.isReversed() ? pip.getStartNode() : pip.getEndNode();
            if (upstreamNode == null || downstreamNode == null) {
                continue;
            }
            BranchStep previous = steps.put(
                downstreamNode,
                new BranchStep(upstreamNode, pip)
            );
            if (previous != null && !previous.upstreamNode.equals(upstreamNode)) {
                hasAmbiguousStep = true;
            }
        }
        this.upstreamByDownstream = Collections.unmodifiableMap(steps);
        this.ambiguous = hasAmbiguousStep;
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
