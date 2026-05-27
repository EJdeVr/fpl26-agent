package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.Node;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.Tile;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

public final class CandidateGroupFeatureService {
    private static final String MAPPING_SCHEMA_VERSION = "rapidwright_mapping_report_v1";
    private static final String ENRICHMENT_SCHEMA_VERSION = "rapidwright_enrichment_v1";
    private static final String GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT =
        "exact_startpoint_to_endpoint";
    private static final String GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER =
        "critical_path_branch_cluster";
    private static final String GROUP_KIND_EXACT_SEED_BOUNDARY = "exact_seed_boundary";
    private static final String SOURCE = "RapidWright routed DCP";
    private static final String FANOUT_SOURCE = "RapidWright netlist/connectivity";
    private static final String VIVADO_CONGESTION_SOURCE =
        "report_design_analysis -congestion";
    private static final String VIVADO_CONGESTION_DEFINITION =
        "Vivado-reported congestion area; level is tool-reported square side length, not low/medium/high.";
    private static final String ROUTE_PRESSURE_SOURCE = "routed_dcp";
    private static final String ROUTE_PRESSURE_DEFINITION =
        "Post-route routed-resource usage proxy; not Vivado congestion.";
    private static final String ROUTE_PRESSURE_SCOPE = "full_routed_dcp";
    private static final String ROUTE_PRESSURE_MODE = "full_design";
    private static final String VIVADO_OVERLAP_SOURCE =
        "overlap with vivado_congestion_summary areas";
    private static final String ROUTE_PRESSURE_OVERLAP_SOURCE =
        "overlap with RapidWright pressure windows";
    private static final String BALANCE_DEFINITION =
        "Interior logic cells only; excludes launch/capture endpoints.";
    private static final String CLOCK_REGION_SPAN_DEFINITION =
        "Distinct RapidWright clock regions touched by resolved candidate-group cells.";
    private static final int DEFAULT_CLB_HEADROOM_EXPANSION_TILES = 8;
    private static final int DEFAULT_MAX_ROUTE_BRANCHES_PER_GROUP = 64;
    private static final int DEFAULT_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT = 256;
    private static final int DEFAULT_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT = 1024;
    private static final int DEFAULT_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY = 65536;
    private static final int DEFAULT_MAX_BRANCH_WALK_PIPS = 32768;
    private static final int DEFAULT_MAX_HOT_NETS_PER_GROUP = 32;
    private static final int DEFAULT_HOT_NET_EVALUATION_LIMIT = 128;
    private static final int DEFAULT_MAX_HOT_NET_SINK_PINS = 8192;
    private static final int DEFAULT_MAX_FANOUT_DIAGNOSTICS_PER_GROUP = 1024;
    private static final int DEFAULT_ROUTE_PRESSURE_WINDOW_WIDTH = 5;
    private static final int DEFAULT_ROUTE_PRESSURE_WINDOW_HEIGHT = 5;
    private static final int DEFAULT_MAX_ROUTE_PRESSURE_REGIONS = 25;
    private static final int DEFAULT_MAX_OVERLAP_REGIONS_PER_GROUP = 25;
    private static final int DEFAULT_HIGH_FANOUT_MIN = 100;

    private final DcpStore store;
    private final Map<RoutePressureCacheKey, RoutePressureSummary> routePressureCache =
        new HashMap<>();

    public CandidateGroupFeatureService(DcpStore store) {
        this.store = store;
    }

    private static final class EnrichmentOptions {
        private final int routeBranchCandidateEvaluationLimit;
        private final int maxEmittedRouteBranchesPerGroup;
        private final int routeBranchDiagnosticEmitLimit;
        private final int maxNetPipsForBranchGeometry;
        private final int maxBranchWalkPips;
        private final int hotNetEvaluationLimit;
        private final int maxEmittedHotNetsPerGroup;
        private final int maxHotNetSinkPins;
        private final int fanoutDiagnosticEmitLimit;
        private final int routePressureWindowWidth;
        private final int routePressureWindowHeight;
        private final int maxRoutePressureRegions;
        private final int maxOverlapRegionsPerGroup;
        private final int clbHeadroomExpansionTiles;

        private EnrichmentOptions(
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

    public String enrichCandidatePathGroups(String paramsJson) {
        String checkpointJson = JsonSupport.requiredObjectField(paramsJson, "checkpoint");
        Path checkpointPath = Path.of(
            JsonSupport.requiredStringField(checkpointJson, "path")
        ).toAbsolutePath().normalize();
        long expectedByteCount = JsonSupport.requiredStrictLongField(checkpointJson, "byte_count");
        String expectedSha256 = JsonSupport.requiredStringField(checkpointJson, "sha256");
        boolean mappingOnly = JsonSupport.requiredBooleanField(paramsJson, "mapping_only");
        String targetClock = JsonSupport.requiredStringField(paramsJson, "target_clock");
        int highFanoutMin = JsonSupport.optionalIntField(
            paramsJson,
            "high_fanout_min",
            DEFAULT_HIGH_FANOUT_MIN
        );
        if (highFanoutMin < 0) {
            throw new IllegalArgumentException("high_fanout_min must be non-negative");
        }
        int routeBranchCandidateEvaluationLimit = JsonSupport.optionalIntField(
            paramsJson,
            "rw_route_branch_candidate_evaluation_limit",
            DEFAULT_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT
        );
        if (routeBranchCandidateEvaluationLimit <= 0) {
            throw new IllegalArgumentException(
                "rw_route_branch_candidate_evaluation_limit must be positive"
            );
        }
        int maxEmittedRouteBranchesPerGroup = JsonSupport.optionalIntField(
            paramsJson,
            "rw_max_emitted_route_branches_per_group",
            DEFAULT_MAX_ROUTE_BRANCHES_PER_GROUP
        );
        if (maxEmittedRouteBranchesPerGroup <= 0) {
            throw new IllegalArgumentException(
                "rw_max_emitted_route_branches_per_group must be positive"
            );
        }
        int routeBranchDiagnosticEmitLimit = JsonSupport.optionalIntField(
            paramsJson,
            "rw_route_branch_diagnostic_emit_limit",
            DEFAULT_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT
        );
        if (routeBranchDiagnosticEmitLimit <= 0) {
            throw new IllegalArgumentException(
                "rw_route_branch_diagnostic_emit_limit must be positive"
            );
        }
        int maxNetPipsForBranchGeometry = JsonSupport.optionalIntField(
            paramsJson,
            "rw_max_net_pips_for_branch_geometry",
            DEFAULT_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY
        );
        if (maxNetPipsForBranchGeometry <= 0) {
            throw new IllegalArgumentException(
                "rw_max_net_pips_for_branch_geometry must be positive"
            );
        }
        int maxBranchWalkPips = JsonSupport.optionalIntField(
            paramsJson,
            "rw_max_branch_walk_pips",
            DEFAULT_MAX_BRANCH_WALK_PIPS
        );
        if (maxBranchWalkPips <= 0) {
            throw new IllegalArgumentException("rw_max_branch_walk_pips must be positive");
        }
        int hotNetEvaluationLimit = JsonSupport.optionalIntField(
            paramsJson,
            "rw_hot_net_evaluation_limit",
            DEFAULT_HOT_NET_EVALUATION_LIMIT
        );
        if (hotNetEvaluationLimit <= 0) {
            throw new IllegalArgumentException("rw_hot_net_evaluation_limit must be positive");
        }
        int maxEmittedHotNetsPerGroup = JsonSupport.optionalIntField(
            paramsJson,
            "rw_max_emitted_hot_nets_per_group",
            DEFAULT_MAX_HOT_NETS_PER_GROUP
        );
        if (maxEmittedHotNetsPerGroup <= 0) {
            throw new IllegalArgumentException(
                "rw_max_emitted_hot_nets_per_group must be positive"
            );
        }
        int maxHotNetSinkPins = JsonSupport.optionalIntField(
            paramsJson,
            "rw_max_hot_net_sink_pins",
            DEFAULT_MAX_HOT_NET_SINK_PINS
        );
        if (maxHotNetSinkPins <= 0) {
            throw new IllegalArgumentException("rw_max_hot_net_sink_pins must be positive");
        }
        int fanoutDiagnosticEmitLimit = JsonSupport.optionalIntField(
            paramsJson,
            "rw_fanout_diagnostic_emit_limit",
            DEFAULT_MAX_FANOUT_DIAGNOSTICS_PER_GROUP
        );
        if (fanoutDiagnosticEmitLimit <= 0) {
            throw new IllegalArgumentException(
                "rw_fanout_diagnostic_emit_limit must be positive"
            );
        }
        int routePressureWindowWidth = JsonSupport.optionalIntField(
            paramsJson,
            "rw_route_pressure_window_width_tiles",
            DEFAULT_ROUTE_PRESSURE_WINDOW_WIDTH
        );
        if (routePressureWindowWidth <= 0) {
            throw new IllegalArgumentException(
                "rw_route_pressure_window_width_tiles must be positive"
            );
        }
        int routePressureWindowHeight = JsonSupport.optionalIntField(
            paramsJson,
            "rw_route_pressure_window_height_tiles",
            DEFAULT_ROUTE_PRESSURE_WINDOW_HEIGHT
        );
        if (routePressureWindowHeight <= 0) {
            throw new IllegalArgumentException(
                "rw_route_pressure_window_height_tiles must be positive"
            );
        }
        int maxRoutePressureRegions = JsonSupport.optionalIntField(
            paramsJson,
            "rw_max_route_pressure_regions",
            DEFAULT_MAX_ROUTE_PRESSURE_REGIONS
        );
        if (maxRoutePressureRegions <= 0) {
            throw new IllegalArgumentException("rw_max_route_pressure_regions must be positive");
        }
        int maxOverlapRegionsPerGroup = JsonSupport.optionalIntField(
            paramsJson,
            "rw_max_overlap_regions_per_group",
            DEFAULT_MAX_OVERLAP_REGIONS_PER_GROUP
        );
        if (maxOverlapRegionsPerGroup <= 0) {
            throw new IllegalArgumentException(
                "rw_max_overlap_regions_per_group must be positive"
            );
        }
        int clbHeadroomExpansionTiles = JsonSupport.optionalIntField(
            paramsJson,
            "rw_clb_headroom_expansion_tiles",
            DEFAULT_CLB_HEADROOM_EXPANSION_TILES
        );
        if (clbHeadroomExpansionTiles < 0) {
            throw new IllegalArgumentException(
                "rw_clb_headroom_expansion_tiles must be non-negative"
            );
        }
        EnrichmentOptions options = new EnrichmentOptions(
            routeBranchCandidateEvaluationLimit,
            maxEmittedRouteBranchesPerGroup,
            routeBranchDiagnosticEmitLimit,
            maxNetPipsForBranchGeometry,
            maxBranchWalkPips,
            hotNetEvaluationLimit,
            maxEmittedHotNetsPerGroup,
            maxHotNetSinkPins,
            fanoutDiagnosticEmitLimit,
            routePressureWindowWidth,
            routePressureWindowHeight,
            maxRoutePressureRegions,
            maxOverlapRegionsPerGroup,
            clbHeadroomExpansionTiles
        );
        VivadoCongestionSummary vivadoCongestionSummary = parseVivadoCongestionSummary(
            JsonSupport.optionalObjectField(paramsJson, "vivado_congestion_summary")
        );
        int expectedGroupCount = JsonSupport.requiredStrictIntField(paramsJson, "candidate_group_count");
        String groupsArrayJson = JsonSupport.requiredArrayField(paramsJson, "candidate_groups");
        List<String> groupJsons = JsonSupport.objectArrayItems(groupsArrayJson);
        if (groupJsons.size() != expectedGroupCount) {
            throw new IllegalArgumentException(
                "candidate_group_count mismatch: expected "
                    + expectedGroupCount
                    + " objects, parsed "
                    + groupJsons.size()
            );
        }
        Design design = store.requireCurrentForIdentity(
            checkpointPath,
            expectedByteCount,
            expectedSha256
        );

        List<GroupMapping> groups = new ArrayList<>();
        Set<String> seenGroupIds = new HashSet<>();
        for (String groupJson : groupJsons) {
            GroupInput input = parseGroupInput(groupJson);
            if (!input.generatedGroupName.equals(input.candidateGroupId)) {
                throw new IllegalArgumentException(
                    "generated_vivado_path_group_name must equal candidate_group_id for "
                        + input.candidateGroupId
                );
            }
            if (!seenGroupIds.add(input.candidateGroupId)) {
                throw new IllegalArgumentException(
                    "Duplicate candidate_group_id: " + input.candidateGroupId
                );
            }
            groups.add(mapGroup(design, input));
        }

        Summary summary = summarize(groups);
        String mappingReportFields = buildMappingReportFields(
            targetClock,
            checkpointPath,
            expectedByteCount,
            expectedSha256,
            groups,
            summary
        );
        if (mappingOnly) {
            return mappingReportFields;
        }
        return buildEnrichmentFields(
            design,
            targetClock,
            checkpointPath,
            expectedByteCount,
            expectedSha256,
            groups,
            summary,
            mappingReportFields,
            highFanoutMin,
            options,
            vivadoCongestionSummary
        );
    }

    private static GroupInput parseGroupInput(String groupJson) {
        String groupKind = JsonSupport.optionalStringField(groupJson, "group_kind");
        String selectorJson = JsonSupport.optionalObjectField(groupJson, "selector");
        if (!selectorJson.isEmpty()) {
            String selectorGroupKind = validateSelector(selectorJson, groupKind);
            if (groupKind.isEmpty()) {
                groupKind = selectorGroupKind;
            }
        }
        if (!isSupportedGroupKind(groupKind)) {
            throw new IllegalArgumentException("Unsupported candidate group_kind: " + groupKind);
        }
        List<String> fromSet = optionalStringArrayField(groupJson, "from_set");
        List<String> toSet = optionalStringArrayField(groupJson, "to_set");
        String firstDataSourcePin = JsonSupport.optionalStringField(
            groupJson,
            "first_data_source_pin"
        );
        if (firstDataSourcePin.isEmpty()) {
            firstDataSourcePin = firstNonEmpty(fromSet, "from_set");
        }
        List<String> timingEndpointPins = optionalStringArrayField(
            groupJson,
            "timing_endpoint_pins"
        );
        if (timingEndpointPins.isEmpty()) {
            timingEndpointPins = toSet;
        }
        return new GroupInput(
            JsonSupport.requiredStringField(groupJson, "candidate_group_id"),
            JsonSupport.requiredStringField(groupJson, "generated_vivado_path_group_name"),
            groupKind,
            optionalBooleanField(groupJson, "no_through_fallback", false),
            fromSet,
            toSet,
            optionalStringArrayField(groupJson, "covered_seed_path_ids"),
            JsonSupport.optionalArrayField(groupJson, "covered_seed_paths"),
            JsonSupport.optionalObjectField(groupJson, "match_anchor"),
            JsonSupport.optionalObjectField(groupJson, "emit_through"),
            JsonSupport.optionalStringField(groupJson, "generated_group_path_tcl"),
            firstDataSourcePin,
            timingEndpointPins,
            optionalStringArrayField(groupJson, "capture_data_pins"),
            JsonSupport.stringArrayField(groupJson, "ordered_pins"),
            JsonSupport.stringArrayField(groupJson, "ordered_cells"),
            JsonSupport.stringArrayField(groupJson, "ordered_nets"),
            parseRouteBranchObservations(groupJson),
            JsonSupport.optionalIntField(groupJson, "representative_path_count", 0),
            JsonSupport.optionalObjectField(groupJson, "vivado_path_evidence_limits"),
            JsonSupport.optionalObjectField(groupJson, "mapping_payload_limits")
        );
    }

    private static String validateSelector(String selectorJson, String topLevelGroupKind) {
        String groupKind = JsonSupport.requiredStringField(selectorJson, "group_kind");
        if (!topLevelGroupKind.isEmpty() && !topLevelGroupKind.equals(groupKind)) {
            throw new IllegalArgumentException("candidate group_kind mismatch");
        }
        if (!isSupportedGroupKind(groupKind)) {
            throw new IllegalArgumentException("Unsupported candidate selector group_kind: " + groupKind);
        }
        if (GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT.equals(groupKind)) {
            List<String> throughDataPins = JsonSupport.stringArrayField(selectorJson, "through_data_pins");
            if (!throughDataPins.isEmpty()) {
                throw new IllegalArgumentException("Candidate selector through_data_pins must be empty");
            }
        }
        return groupKind;
    }

    private static boolean isSupportedGroupKind(String groupKind) {
        return GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT.equals(groupKind)
            || GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER.equals(groupKind)
            || GROUP_KIND_EXACT_SEED_BOUNDARY.equals(groupKind);
    }

    private static List<String> optionalStringArrayField(String json, String fieldName) {
        String arrayJson = JsonSupport.optionalArrayField(json, fieldName);
        if (arrayJson.isEmpty()) {
            return new ArrayList<>();
        }
        return JsonSupport.stringArrayField(json, fieldName);
    }

    private static boolean optionalBooleanField(
        String json,
        String fieldName,
        boolean defaultValue
    ) {
        try {
            return JsonSupport.requiredBooleanField(json, fieldName);
        } catch (IllegalArgumentException exc) {
            return defaultValue;
        }
    }

    private static String firstNonEmpty(List<String> values, String fieldName) {
        for (String value : values) {
            if (value != null && !value.isBlank()) {
                return value;
            }
        }
        throw new IllegalArgumentException(fieldName + " must contain at least one object");
    }

    private static List<RouteBranchObservation> parseRouteBranchObservations(String groupJson) {
        String observationsArray = JsonSupport.requiredArrayField(
            groupJson,
            "route_branch_observations"
        );
        List<RouteBranchObservation> observations = new ArrayList<>();
        for (String observationJson : JsonSupport.objectArrayItems(observationsArray)) {
            observations.add(
                new RouteBranchObservation(
                    JsonSupport.requiredStringField(observationJson, "net"),
                    JsonSupport.requiredStringField(observationJson, "source_pin"),
                    JsonSupport.requiredStringField(observationJson, "sink_pin"),
                    JsonSupport.requiredStrictIntField(observationJson, "path_rank"),
                    JsonSupport.requiredStrictIntField(observationJson, "net_index")
                )
            );
        }
        return observations;
    }

    private static VivadoCongestionSummary parseVivadoCongestionSummary(String summaryJson) {
        if (summaryJson == null || summaryJson.isEmpty()) {
            return VivadoCongestionSummary.notCollected("not_provided");
        }
        String source = JsonSupport.optionalStringField(summaryJson, "source");
        if (!source.isEmpty() && !VIVADO_CONGESTION_SOURCE.equals(source)) {
            throw new IllegalArgumentException("vivado_congestion_summary.source mismatch");
        }
        boolean collected = JsonSupport.requiredBooleanField(summaryJson, "collected");
        String stage = JsonSupport.optionalStringField(summaryJson, "stage");
        if (!collected) {
            String reason = JsonSupport.optionalStringField(summaryJson, "reason");
            return VivadoCongestionSummary.notCollected(
                reason.isEmpty() ? "not_collected" : reason
            );
        }
        String areasArray = JsonSupport.requiredArrayField(summaryJson, "areas");
        List<VivadoCongestionArea> areas = new ArrayList<>();
        for (String areaJson : JsonSupport.objectArrayItems(areasArray)) {
            String bboxJson = JsonSupport.requiredObjectField(areaJson, "bbox_tiles");
            BBox bbox = new BBox();
            int xmin = JsonSupport.requiredStrictIntField(bboxJson, "xmin");
            int xmax = JsonSupport.requiredStrictIntField(bboxJson, "xmax");
            int ymin = JsonSupport.requiredStrictIntField(bboxJson, "ymin");
            int ymax = JsonSupport.requiredStrictIntField(bboxJson, "ymax");
            if (xmax < xmin || ymax < ymin) {
                throw new IllegalArgumentException(
                    "vivado_congestion_summary area bbox bounds are inverted"
                );
            }
            bbox.include(xmin, ymin);
            bbox.include(xmax, ymax);
            Double utilizationPercent = null;
            if (areaJson.contains("\"routing_utilization_percent\"")) {
                utilizationPercent = JsonSupport.requiredDoubleField(
                    areaJson,
                    "routing_utilization_percent"
                );
            }
            areas.add(
                new VivadoCongestionArea(
                    JsonSupport.requiredStringField(areaJson, "area_id"),
                    JsonSupport.requiredStrictIntField(areaJson, "level"),
                    JsonSupport.requiredStringField(areaJson, "direction"),
                    bbox,
                    utilizationPercent
                )
            );
        }
        areas.sort(
            Comparator.comparing((VivadoCongestionArea area) -> area.areaId)
                .thenComparingInt(area -> area.level)
                .thenComparing(area -> area.direction)
        );
        return new VivadoCongestionSummary(true, "", stage, areas);
    }

    private static GroupMapping mapGroup(Design design, GroupInput input) {
        GroupMapping result = new GroupMapping(input);
        for (String cellName : uniqueOrdered(input.orderedCells)) {
            Cell cell = design.getCell(cellName);
            if (cell == null) {
                result.unresolvedCells.add(new Unresolved(cellName, "cell_not_found"));
                continue;
            }
            result.resolvedCellNames.add(cellName);
            result.resolvedCellsByName.put(cellName, cell);
            includeCellPlacement(result, cell);
        }

        List<Net> resolvedNets = new ArrayList<>();
        for (String netName : uniqueOrdered(input.orderedNets)) {
            Net net = design.getNet(netName);
            if (net == null) {
                result.unresolvedNets.add(new Unresolved(netName, "net_not_found"));
                continue;
            }
            result.resolvedNetNames.add(netName);
            result.resolvedNetsByName.put(netName, net);
            resolvedNets.add(net);
            includeNetRoute(result, net);
        }

        for (String pinName : uniqueOrdered(input.orderedPins)) {
            PinResolution resolution = resolvePin(design, pinName);
            if (resolution.sitePin == null) {
                result.unresolvedPins.add(new Unresolved(pinName, resolution.reason));
                continue;
            }
            result.resolvedPinNames.add(pinName);
            result.resolvedPinsByName.put(pinName, resolution.sitePin);
            includeSitePin(result, resolution.sitePin);
        }

        result.routeAvailability.netsWithPhysicalNet = resolvedNets.size();
        result.routeAvailability.netsMissingPhysicalNet = result.unresolvedNets.size();
        result.routeAvailability.netsWithPips = result.netsWithPips.size();
        result.routeAvailability.netsWithoutPips =
            resolvedNets.size() - result.routeAvailability.netsWithPips;
        result.routeAvailability.uniqueRouteTileCount = result.routeTileNames.size();
        result.routeAvailability.uniqueRoutePipCount = result.routePipKeys.size();
        return result;
    }

    private static GeometryResult computePlacementGeometry(
        Design design,
        GroupMapping group,
        EnrichmentOptions options
    ) {
        GeometryResult geometry = new GeometryResult();

        SitePinInst launchPin = group.resolvedPinsByName.get(group.input.firstDataSourcePin);
        if (launchPin == null) {
            geometry.launchUnavailableReason = "launch_data_pin_unresolved";
            geometry.diagnostics.add(
                new Diagnostic("launch_data_pin_xy", geometry.launchUnavailableReason)
            );
        } else {
            geometry.launch = coordinateFromSitePin(launchPin);
            if (geometry.launch == null) {
                geometry.launchUnavailableReason = "launch_data_pin_tile_unavailable";
                geometry.diagnostics.add(
                    new Diagnostic("launch_data_pin_xy", geometry.launchUnavailableReason)
                );
            }
        }

        List<String> captureEndpointPins = captureEndpointPinNames(group.input);
        List<Coordinate> captureCoordinates = new ArrayList<>();
        boolean unresolvedCapturePin = false;
        int unresolvedCapturePinCount = 0;
        for (String pinName : captureEndpointPins) {
            SitePinInst capturePin = group.resolvedPinsByName.get(pinName);
            Coordinate captureCoordinate =
                capturePin == null ? null : coordinateFromSitePin(capturePin);
            if (captureCoordinate == null) {
                unresolvedCapturePin = true;
                unresolvedCapturePinCount++;
                geometry.diagnostics.add(
                    new Diagnostic("capture_data_pin_centroid_xy", "capture_endpoint_pin_unresolved")
                );
            } else {
                captureCoordinates.add(captureCoordinate);
            }
        }
        geometry.captureEndpointPinCount = captureEndpointPins.size();
        geometry.resolvedCaptureEndpointPinCount = captureCoordinates.size();
        geometry.unresolvedCaptureEndpointPinCount = unresolvedCapturePinCount;
        if (captureEndpointPins.isEmpty()) {
            geometry.captureUnavailableReason = "no_capture_endpoint_pins_in_payload";
        } else if (captureCoordinates.isEmpty()) {
            geometry.captureUnavailableReason = "no_resolved_capture_endpoint_pins";
        } else {
            geometry.captureCentroid = Coordinate.centroid(captureCoordinates);
            geometry.captureSpreadTiles = maxManhattanDistance(captureCoordinates);
            if (unresolvedCapturePin) {
                geometry.diagnostics.add(
                    new Diagnostic(
                        "capture_data_pin_centroid_xy",
                        "partial_capture_endpoint_pin_unresolved"
                    )
                );
            }
        }
        if (geometry.captureUnavailableReason != null) {
            geometry.diagnostics.add(
                new Diagnostic("capture_data_pin_centroid_xy", geometry.captureUnavailableReason)
            );
        }

        if (geometry.launch != null && geometry.captureCentroid != null) {
            geometry.sourceToCaptureDistanceTiles =
                manhattanDistance(geometry.launch, geometry.captureCentroid);
            geometry.endpointMidpoint = Coordinate.midpoint(geometry.launch, geometry.captureCentroid);
        }

        BBox cellBbox = new BBox();
        List<CellCoordinate> interiorCoordinates = new ArrayList<>();
        Set<String> endpointCellNames = endpointCellNames(group.input);
        Set<String> clockRegions = new LinkedHashSet<>();
        for (Map.Entry<String, Cell> entry : group.resolvedCellsByName.entrySet()) {
            Cell cell = entry.getValue();
            Tile tile = cell.getTile();
            if (tile == null) {
                continue;
            }
            cellBbox.include(tile);
            String clockRegion = clockRegionName(cell);
            if (clockRegion != null && !clockRegion.isBlank()) {
                clockRegions.add(clockRegion);
            }
            if (!endpointCellNames.contains(entry.getKey())) {
                interiorCoordinates.add(new CellCoordinate(entry.getKey(), coordinateFromTile(tile)));
            }
        }
        geometry.cellBbox = cellBbox.hasAny() ? cellBbox : null;
        geometry.clockRegionSpan = clockRegions.size();
        if (geometry.cellBbox == null) {
            geometry.cellBboxUnavailableReason = "no_resolved_candidate_cells_with_tiles";
            geometry.diagnostics.add(
                new Diagnostic("cell_bbox_tiles", geometry.cellBboxUnavailableReason)
            );
        }

        if (interiorCoordinates.isEmpty()) {
            geometry.interiorUnavailableReason = "no_interior_logic_cells";
            geometry.balanceUnavailableReason = geometry.interiorUnavailableReason;
            geometry.diagnostics.add(
                new Diagnostic("interior_logic_centroid_xy", geometry.interiorUnavailableReason)
            );
        } else {
            List<Coordinate> interiorPoints = new ArrayList<>();
            for (CellCoordinate coordinate : interiorCoordinates) {
                interiorPoints.add(coordinate.coordinate);
            }
            geometry.interiorCentroid = Coordinate.centroid(interiorPoints);
            if (geometry.launch == null || geometry.captureCentroid == null) {
                geometry.balanceUnavailableReason = "launch_or_capture_geometry_unavailable";
            } else {
                geometry.logicBalance = computeLogicBalance(
                    geometry.launch,
                    geometry.captureCentroid,
                    geometry.interiorCentroid,
                    interiorCoordinates
                );
            }
        }

        geometry.clbHeadroom = computeClbHeadroom(
            design,
            geometry.cellBbox,
            options.clbHeadroomExpansionTiles
        );
        geometry.endpointMix = computeEndpointMix(group, endpointPinNames(group.input));
        return geometry;
    }

    private static LogicBalance computeLogicBalance(
        Coordinate launch,
        Coordinate capture,
        Coordinate interiorCentroid,
        List<CellCoordinate> interiorCells
    ) {
        double dx = capture.x - launch.x;
        double dy = capture.y - launch.y;
        double lengthSquared = dx * dx + dy * dy;
        double alongFraction = projectionFraction(launch, dx, dy, lengthSquared, interiorCentroid);
        double perpendicularOffset;
        if (lengthSquared == 0.0) {
            perpendicularOffset = euclideanDistance(interiorCentroid, launch);
        } else {
            double cross =
                Math.abs(dx * (launch.y - interiorCentroid.y) - (launch.x - interiorCentroid.x) * dy);
            perpendicularOffset = cross / Math.sqrt(lengthSquared);
        }
        int sourceSideCount = 0;
        for (CellCoordinate cell : interiorCells) {
            double fraction = projectionFraction(launch, dx, dy, lengthSquared, cell.coordinate);
            if (fraction < 0.5) {
                sourceSideCount++;
            }
        }
        int cellCount = interiorCells.size();
        LogicBalance balance = new LogicBalance();
        balance.alongLaunchToCaptureFraction = clamp01(alongFraction);
        balance.perpendicularOffsetTiles = perpendicularOffset;
        balance.sourceSideCellFraction = (double) sourceSideCount / (double) cellCount;
        balance.sinkSideCellFraction = (double) (cellCount - sourceSideCount) / (double) cellCount;
        return balance;
    }

    private static ClbHeadroom computeClbHeadroom(
        Design design,
        BBox cellBbox,
        int expansionTiles
    ) {
        ClbHeadroom headroom = new ClbHeadroom();
        headroom.expansionTiles = expansionTiles;
        if (cellBbox == null || !cellBbox.hasAny()) {
            headroom.unavailableReason = "cell_bbox_unavailable";
            return headroom;
        }
        BBox expanded = cellBbox.expanded(expansionTiles);
        headroom.expandedBbox = expanded;
        for (Site site : design.getDevice().getAllSites()) {
            if (!isClbLikeSite(site)) {
                continue;
            }
            Tile tile = site.getTile();
            if (tile == null || !expanded.contains(tile)) {
                continue;
            }
            headroom.availableClbLikeSites++;
            if (design.getSiteInstFromSite(site) != null) {
                headroom.occupiedClbLikeSites++;
            }
        }
        if (headroom.availableClbLikeSites <= 0) {
            headroom.unavailableReason = "no_clb_like_sites_in_expanded_bbox";
            return headroom;
        }
        double raw =
            (double) (headroom.availableClbLikeSites - headroom.occupiedClbLikeSites)
                / (double) headroom.availableClbLikeSites;
        headroom.value = clamp01(raw);
        return headroom;
    }

    private static EndpointMix computeEndpointMix(GroupMapping group, List<String> endpointPins) {
        EndpointMix mix = new EndpointMix();
        for (String pinName : endpointPins) {
            String cellName = cellNameFromPin(pinName);
            Cell cell = cellName == null ? null : group.resolvedCellsByName.get(cellName);
            String classification = classifyEndpointCell(cell);
            if (classification == null) {
                mix.unclassifiedEndpointCount++;
                continue;
            }
            mix.classifiedEndpointCount++;
            switch (classification) {
                case "clb":
                    mix.clbCount++;
                    break;
                case "bram":
                    mix.bramCount++;
                    break;
                case "dsp":
                    mix.dspCount++;
                    break;
                case "uram":
                    mix.uramCount++;
                    break;
                default:
                    mix.unclassifiedEndpointCount++;
                    mix.classifiedEndpointCount--;
                    break;
            }
        }
        if (mix.classifiedEndpointCount == 0) {
            mix.unavailableReason = "no_classified_endpoint_cells";
        }
        return mix;
    }

    private static FanoutResult computeFanout(
        GroupMapping group,
        RouteBranchResult routeBranches,
        int highFanoutMin,
        EnrichmentOptions options
    ) {
        FanoutResult result = new FanoutResult(
            highFanoutMin,
            options.hotNetEvaluationLimit,
            options.maxEmittedHotNetsPerGroup,
            options.maxHotNetSinkPins,
            options.fanoutDiagnosticEmitLimit
        );
        Map<String, FanoutAccumulator> netsByName = fanoutAccumulators(group, routeBranches);
        result.consideredNetCount = netsByName.size();
        List<HotNetCandidate> hotCandidates = new ArrayList<>();
        for (FanoutAccumulator accumulator : netsByName.values()) {
            Net net = group.resolvedNetsByName.get(accumulator.netName);
            if (net == null) {
                result.addDiagnostic(
                    new FanoutDiagnostic(
                        group.input.candidateGroupId,
                        accumulator.netName,
                        "net_not_resolved"
                    )
                );
                continue;
            }
            boolean clockLike = net.isClockNet();
            int fanout = Math.max(0, net.getFanOut());
            if (clockLike) {
                result.clockLikeNetCount++;
                continue;
            }
            result.consideredNonClockNetCount++;
            result.maxFanout = Math.max(result.maxFanout, fanout);
            if (fanout < highFanoutMin) {
                continue;
            }
            hotCandidates.add(new HotNetCandidate(accumulator, net, fanout));
        }
        hotCandidates.sort(HotNetCandidate.ORDER);
        result.hotNetCount = hotCandidates.size();
        result.hotNetCandidatesCount = hotCandidates.size();
        int evaluationCount = Math.min(options.hotNetEvaluationLimit, hotCandidates.size());
        result.hotNetEvaluationCount = evaluationCount;
        result.hotNetOmittedBeforeSinkScanCount = Math.max(
            0,
            hotCandidates.size() - evaluationCount
        );

        List<HotNetEvidence> hotNets = new ArrayList<>();
        for (int index = 0; index < evaluationCount; index++) {
            HotNetCandidate candidate = hotCandidates.get(index);
            HotNetEvidence evidence = computeHotNetEvidence(
                group,
                candidate.accumulator,
                candidate.net,
                candidate.fanout,
                options.maxHotNetSinkPins
            );
            hotNets.add(evidence);
            result.recordHotNetEvidence(evidence);
            result.sinkClusterScoreMax = Math.max(
                result.sinkClusterScoreMax,
                evidence.sinkClusterScore
            );
            if ("sampled".equals(evidence.loadGeometryStatus)) {
                result.addDiagnostic(
                    new FanoutDiagnostic(
                        group.input.candidateGroupId,
                        evidence.netName,
                        "hot_net_sink_scan_limited",
                        false,
                        evidence.fanout,
                        evidence.criticalGroupCoverage,
                        candidate.accumulator.representativePathRankForDiagnostic(),
                        candidate.accumulator.representativeNetIndexForDiagnostic(),
                        evidence.sinkScanLimit,
                        evidence.sinkScanSourceCount,
                        evidence.sinkScanInspectedCount,
                        evidence.sinkScanOmittedCount
                    )
                );
            }
        }
        for (int index = evaluationCount; index < hotCandidates.size(); index++) {
            HotNetCandidate candidate = hotCandidates.get(index);
            result.addDiagnostic(
                new FanoutDiagnostic(
                    group.input.candidateGroupId,
                    candidate.accumulator.netName,
                    "hot_net_evaluation_window_omitted",
                    true,
                    candidate.fanout,
                    candidate.accumulator.coverage(),
                    candidate.accumulator.representativePathRankForDiagnostic(),
                    candidate.accumulator.representativeNetIndexForDiagnostic(),
                    -1,
                    -1,
                    -1,
                    -1
                )
            );
        }
        hotNets.sort(
            Comparator.comparingInt((HotNetEvidence evidence) -> evidence.criticalGroupCoverage)
                .reversed()
                .thenComparing(Comparator.comparingInt((HotNetEvidence evidence) -> evidence.fanout).reversed())
                .thenComparing(Comparator.comparingInt((HotNetEvidence evidence) -> evidence.loadBboxAreaForSort()).reversed())
                .thenComparing(evidence -> evidence.netName)
        );
        int limit = Math.min(options.maxEmittedHotNetsPerGroup, hotNets.size());
        for (int index = 0; index < limit; index++) {
            result.topHotNets.add(hotNets.get(index));
        }
        result.computedHotNetOmittedByEmitCapCount = Math.max(0, hotNets.size() - limit);
        for (int index = limit; index < hotNets.size(); index++) {
            HotNetEvidence evidence = hotNets.get(index);
            result.addDiagnostic(
                new FanoutDiagnostic(
                    group.input.candidateGroupId,
                    evidence.netName,
                    "hot_net_cap_omitted",
                    true,
                    evidence.fanout,
                    evidence.criticalGroupCoverage,
                    -1,
                    -1,
                    evidence.sinkScanLimit,
                    evidence.sinkScanSourceCount,
                    evidence.sinkScanInspectedCount,
                    evidence.sinkScanOmittedCount
                )
            );
        }
        result.sinkClusterScoreMax = clamp01(result.sinkClusterScoreMax);
        result.diagnostics.sort(
            Comparator.comparing((FanoutDiagnostic diagnostic) -> diagnostic.candidateGroupId)
                .thenComparing(diagnostic -> diagnostic.netName)
                .thenComparing(diagnostic -> diagnostic.reason)
        );
        return result;
    }

    private static Map<String, FanoutAccumulator> fanoutAccumulators(
        GroupMapping group,
        RouteBranchResult routeBranches
    ) {
        Map<String, FanoutAccumulator> netsByName = new LinkedHashMap<>();
        for (RouteBranchObservation observation : group.input.routeBranchObservations) {
            FanoutAccumulator accumulator = netsByName.computeIfAbsent(
                observation.netName,
                FanoutAccumulator::new
            );
            accumulator.pathRanks.add(observation.pathRank);
            accumulator.representativePathRank = Math.min(
                accumulator.representativePathRank,
                observation.pathRank
            );
            accumulator.representativeNetIndex = Math.min(
                accumulator.representativeNetIndex,
                observation.netIndex
            );
            if (accumulator.sourcePinName == null || observation.netIndex < accumulator.sourceNetIndex) {
                accumulator.sourcePinName = observation.sourcePinName;
                accumulator.sourceNetIndex = observation.netIndex;
            }
        }
        for (RouteBranchEvidence branch : routeBranches.branches) {
            FanoutAccumulator accumulator = netsByName.computeIfAbsent(
                branch.netName,
                FanoutAccumulator::new
            );
            accumulator.fromResolvedRouteBranch = true;
            if (accumulator.sourcePinName == null) {
                accumulator.sourcePinName = branch.sourcePinName;
            }
            accumulator.representativePathRank = Math.min(
                accumulator.representativePathRank,
                branch.representativePathRank
            );
        }
        if (netsByName.isEmpty()) {
            for (String netName : uniqueOrdered(group.input.orderedNets)) {
                FanoutAccumulator accumulator = netsByName.computeIfAbsent(
                    netName,
                    FanoutAccumulator::new
                );
                accumulator.pathRanks.add(1);
                accumulator.representativePathRank = 1;
                accumulator.representativeNetIndex = 0;
            }
        }
        return netsByName;
    }

    private static HotNetEvidence computeHotNetEvidence(
        GroupMapping group,
        FanoutAccumulator accumulator,
        Net net,
        int fanout,
        int maxHotNetSinkPins
    ) {
        List<SinkPoint> sinkPoints = new ArrayList<>();
        BBox loadBbox = new BBox();
        int unresolvedLoadCount = 0;
        List<SitePinInst> sinkPins = net.getSinkPins();
        int sinkScanSourceCount = sinkPins == null ? 0 : sinkPins.size();
        int sinkScanInspectedCount = 0;
        if (sinkPins != null) {
            int scanCount = Math.min(maxHotNetSinkPins, sinkPins.size());
            for (int index = 0; index < scanCount; index++) {
                SitePinInst sinkPin = sinkPins.get(index);
                sinkScanInspectedCount++;
                Tile tile = sinkPin == null ? null : sinkPin.getTile();
                if (tile == null) {
                    unresolvedLoadCount++;
                    continue;
                }
                sinkPoints.add(new SinkPoint(tile.getColumn(), tile.getRow()));
                loadBbox.include(tile);
            }
        }
        int sinkScanOmittedCount = Math.max(0, sinkScanSourceCount - sinkScanInspectedCount);
        boolean sampledMetricsAreExact = sinkPins != null && sinkScanOmittedCount == 0;
        String loadGeometryStatus;
        String samplingPolicy;
        if (sinkPins == null) {
            loadGeometryStatus = "unavailable";
            samplingPolicy = "sink_pins_unavailable";
        } else if (sinkScanOmittedCount > 0) {
            loadGeometryStatus = "sampled";
            samplingPolicy = "rapidwright_sink_order_prefix";
        } else if (sinkPoints.isEmpty() || !loadBbox.hasAny()) {
            loadGeometryStatus = "unavailable";
            samplingPolicy = "all_sinks";
        } else {
            loadGeometryStatus = "exact";
            samplingPolicy = "all_sinks";
        }
        Integer loadBboxArea = null;
        Coordinate loadCentroid = null;
        String loadGeometryReason = null;
        if (sinkPoints.isEmpty() || !loadBbox.hasAny()) {
            loadGeometryReason = sinkScanOmittedCount > 0
                ? "no_resolved_sampled_load_tiles"
                : "no_resolved_load_tiles";
        } else {
            loadBboxArea = loadBbox.areaTiles2();
            loadCentroid = centroidFromSinkPoints(sinkPoints);
        }

        Tile driverTile = fanoutDriverTile(group, accumulator, net);
        String driverTileKey = driverTile == null ? "" : tileKey(driverTile);
        Double driverToLoadCentroidDistance = null;
        String driverDistanceReason = null;
        if (driverTile == null) {
            driverDistanceReason = "driver_tile_unavailable";
        } else if (loadCentroid == null) {
            driverDistanceReason = loadGeometryReason;
        } else {
            driverToLoadCentroidDistance = manhattanDistance(
                new Coordinate(driverTile.getColumn(), driverTile.getRow()),
                loadCentroid
            );
        }
        int bboxSpan = loadBbox.hasAny()
            ? Math.max(loadBbox.xmax - loadBbox.xmin, loadBbox.ymax - loadBbox.ymin)
            : 0;
        return new HotNetEvidence(
            accumulator.netName,
            fanout,
            accumulator.coverage(),
            loadBbox,
            loadBboxArea,
            loadCentroid,
            loadGeometryReason,
            driverTileKey,
            driverToLoadCentroidDistance,
            driverDistanceReason,
            sinkClusterScore(sinkPoints, bboxSpan),
            sinkPoints.size(),
            unresolvedLoadCount,
            accumulator.fromResolvedRouteBranch,
            accumulator.sourcePinName == null ? "" : accumulator.sourcePinName,
            loadGeometryStatus,
            maxHotNetSinkPins,
            sinkScanSourceCount,
            sinkScanInspectedCount,
            sinkScanOmittedCount,
            samplingPolicy,
            sampledMetricsAreExact,
            sinkPins != null && sinkScanOmittedCount > 0
        );
    }

    private static Tile fanoutDriverTile(
        GroupMapping group,
        FanoutAccumulator accumulator,
        Net net
    ) {
        if (accumulator.sourcePinName != null) {
            SitePinInst mapped = group.resolvedPinsByName.get(accumulator.sourcePinName);
            if (mapped != null && mapped.getTile() != null) {
                return mapped.getTile();
            }
        }
        SitePinInst source = net.getSource();
        return source == null ? null : source.getTile();
    }

    private static double sinkClusterScore(List<SinkPoint> sinkPoints, int bboxSpan) {
        if (sinkPoints.size() < 2 || bboxSpan <= 0) {
            return 0.0;
        }
        List<SinkPoint> sortedPoints = new ArrayList<>(sinkPoints);
        sortedPoints.sort(SinkPoint.ORDER);
        SinkPoint[] centers = farthestApartSinkPoints(sortedPoints);
        if (centers[0].distanceTo(centers[1]) == 0) {
            return 0.0;
        }

        List<SinkPoint> firstCluster = new ArrayList<>();
        List<SinkPoint> secondCluster = new ArrayList<>();
        for (SinkPoint point : sortedPoints) {
            int firstDistance = point.distanceTo(centers[0]);
            int secondDistance = point.distanceTo(centers[1]);
            if (firstDistance <= secondDistance) {
                firstCluster.add(point);
            } else {
                secondCluster.add(point);
            }
        }
        if (firstCluster.isEmpty() || secondCluster.isEmpty()) {
            return 0.0;
        }

        Coordinate firstCentroid = centroidFromSinkPoints(firstCluster);
        Coordinate secondCentroid = centroidFromSinkPoints(secondCluster);
        double centroidSeparation = manhattanDistance(firstCentroid, secondCentroid);
        double separationScore = clamp01(centroidSeparation / (double) bboxSpan);
        double balancePenalty =
            (2.0 * (double) Math.min(firstCluster.size(), secondCluster.size()))
                / (double) sortedPoints.size();
        double withinSpread = totalCentroidDistance(firstCluster, firstCentroid)
            + totalCentroidDistance(secondCluster, secondCentroid);
        double meanWithinSpread = withinSpread / (double) sortedPoints.size();
        double compactnessPenalty = 1.0 - clamp01((2.0 * meanWithinSpread) / (double) bboxSpan);
        return clamp01(separationScore * balancePenalty * compactnessPenalty);
    }

    private static SinkPoint[] farthestApartSinkPoints(List<SinkPoint> sortedPoints) {
        SinkPoint minSum = sortedPoints.get(0);
        SinkPoint maxSum = sortedPoints.get(0);
        SinkPoint minDiff = sortedPoints.get(0);
        SinkPoint maxDiff = sortedPoints.get(0);
        for (SinkPoint point : sortedPoints) {
            int sum = point.x + point.y;
            if (sum < minSum.x + minSum.y) {
                minSum = point;
            }
            if (sum > maxSum.x + maxSum.y) {
                maxSum = point;
            }
            int diff = point.x - point.y;
            if (diff < minDiff.x - minDiff.y) {
                minDiff = point;
            }
            if (diff > maxDiff.x - maxDiff.y) {
                maxDiff = point;
            }
        }
        return minSum.distanceTo(maxSum) >= minDiff.distanceTo(maxDiff)
            ? new SinkPoint[] { minSum, maxSum }
            : new SinkPoint[] { minDiff, maxDiff };
    }

    private static Coordinate centroidFromSinkPoints(List<SinkPoint> points) {
        double sumX = 0.0;
        double sumY = 0.0;
        for (SinkPoint point : points) {
            sumX += point.x;
            sumY += point.y;
        }
        return new Coordinate(sumX / (double) points.size(), sumY / (double) points.size());
    }

    private static double totalCentroidDistance(List<SinkPoint> points, Coordinate centroid) {
        double total = 0.0;
        for (SinkPoint point : points) {
            total += manhattanDistance(centroid, new Coordinate(point.x, point.y));
        }
        return total;
    }

    private static RouteBranchResult computeRouteBranches(
        Design design,
        GroupMapping group,
        Map<Net, RoutedNetGraph> routedNetGraphs,
        EnrichmentOptions options
    ) {
        RouteBranchResult result = new RouteBranchResult();
        result.candidateEvaluationLimit = options.routeBranchCandidateEvaluationLimit;
        result.maxEmittedBranches = options.maxEmittedRouteBranchesPerGroup;
        result.diagnosticEmitLimit = options.routeBranchDiagnosticEmitLimit;
        result.maxNetPipsForBranchGeometry = options.maxNetPipsForBranchGeometry;
        result.maxBranchWalkPips = options.maxBranchWalkPips;
        Map<BranchKey, BranchAccumulator> branchesByKey = new LinkedHashMap<>();
        for (RouteBranchObservation observation : group.input.routeBranchObservations) {
            BranchKey key = new BranchKey(
                observation.netName,
                observation.sourcePinName,
                observation.sinkPinName
            );
            BranchAccumulator accumulator = branchesByKey.get(key);
            if (accumulator == null) {
                accumulator = new BranchAccumulator(key);
                branchesByKey.put(key, accumulator);
            }
            accumulator.appearsInPathCount++;
            accumulator.representativePathRank = Math.min(
                accumulator.representativePathRank,
                observation.pathRank
            );
            accumulator.representativeNetIndex = Math.min(
                accumulator.representativeNetIndex,
                observation.netIndex
            );
        }
        result.branchCandidateCount = branchesByKey.size();
        List<BranchAccumulator> rankedCandidates = new ArrayList<>(branchesByKey.values());
        rankedCandidates.sort(routeBranchCandidateComparator());
        result.candidateEvaluationCount = Math.min(
            options.routeBranchCandidateEvaluationLimit,
            rankedCandidates.size()
        );
        result.candidateOmittedBeforeEvaluationCount =
            rankedCandidates.size() - result.candidateEvaluationCount;
        List<RouteBranchEvidence> computedBranches = new ArrayList<>();
        for (int index = 0; index < result.candidateEvaluationCount; index++) {
            BranchAccumulator branch = rankedCandidates.get(index);
            RouteBranchComputation computation = computeRouteBranchEvidence(
                design,
                group,
                branch,
                routedNetGraphs,
                options.maxNetPipsForBranchGeometry,
                options.maxBranchWalkPips
            );
            if (computation.evidence != null) {
                computedBranches.add(computation.evidence);
            } else if (computation.fallback != null) {
                result.geometryFallbacks.add(computation.fallback);
                result.addDiagnostic(computation.diagnostic);
            } else {
                result.addDiagnostic(computation.diagnostic);
            }
        }
        result.computedBranchCount = computedBranches.size();
        result.partialRouteGeometryBranchCount = result.geometryFallbacks.size();
        result.netPipLimitedBranchCount = countRouteGeometryFallbacks(
            result.geometryFallbacks,
            "net_pip_limited"
        );
        result.branchWalkLimitedBranchCount = countRouteGeometryFallbacks(
            result.geometryFallbacks,
            "branch_walk_limited"
        );
        result.evaluatedUnavailableCount =
            result.candidateEvaluationCount
                - result.computedBranchCount
                - result.partialRouteGeometryBranchCount;
        for (int index = result.candidateEvaluationCount; index < rankedCandidates.size(); index++) {
            BranchAccumulator branch = rankedCandidates.get(index);
            result.addDiagnostic(
                new RouteBranchDiagnostic(
                    group.input.candidateGroupId,
                    branch.key.netName,
                    branch.key.sourcePinName,
                    branch.key.sinkPinName,
                    "route_branch_candidate_evaluation_window_omitted",
                    true,
                    branch.appearsInPathCount,
                    normalizedRepresentativePathRank(branch),
                    normalizedRepresentativeNetIndex(branch)
                )
            );
        }
        computedBranches.sort(
            Comparator.comparingInt((RouteBranchEvidence branch) -> branch.appearsInPathCount)
                .reversed()
                .thenComparingInt(branch -> branch.representativePathRank)
                .thenComparing(
                    Comparator.comparingDouble((RouteBranchEvidence branch) -> branch.detourRatio)
                        .reversed()
                )
                .thenComparingInt(branch -> branch.representativeNetIndex)
                .thenComparing(branch -> branch.netName)
                .thenComparing(branch -> branch.sourcePinName)
                .thenComparing(branch -> branch.sinkPinName)
        );
        int limit = Math.min(options.maxEmittedRouteBranchesPerGroup, computedBranches.size());
        result.computedBranchOmittedByEmitCapCount = computedBranches.size() - limit;
        for (int index = 0; index < limit; index++) {
            RouteBranchEvidence branch = computedBranches.get(index);
            branch.branchIndex = index + 1;
            result.branches.add(branch);
        }
        for (int index = limit; index < computedBranches.size(); index++) {
            RouteBranchEvidence branch = computedBranches.get(index);
            result.addDiagnostic(
                new RouteBranchDiagnostic(
                    group.input.candidateGroupId,
                    branch.netName,
                    branch.sourcePinName,
                    branch.sinkPinName,
                    "route_branch_cap_omitted",
                    true,
                    branch.appearsInPathCount,
                    branch.representativePathRank,
                    branch.representativeNetIndex
                )
            );
        }
        result.diagnostics.sort(
            Comparator.comparing((RouteBranchDiagnostic diagnostic) -> diagnostic.candidateGroupId)
                .thenComparing(diagnostic -> diagnostic.netName)
                .thenComparing(diagnostic -> diagnostic.sourcePinName)
                .thenComparing(diagnostic -> diagnostic.sinkPinName)
                .thenComparing(diagnostic -> diagnostic.reason)
        );
        result.geometryFallbacks.sort(
            Comparator.comparing((RouteBranchGeometryFallback fallback) -> fallback.netName)
                .thenComparing(fallback -> fallback.sourcePinName)
                .thenComparing(fallback -> fallback.sinkPinName)
                .thenComparing(fallback -> fallback.routeGeometryStatus)
        );
        return result;
    }

    private static int countRouteGeometryFallbacks(
        List<RouteBranchGeometryFallback> fallbacks,
        String status
    ) {
        int count = 0;
        for (RouteBranchGeometryFallback fallback : fallbacks) {
            if (status.equals(fallback.routeGeometryStatus)) {
                count++;
            }
        }
        return count;
    }

    private static Comparator<BranchAccumulator> routeBranchCandidateComparator() {
        return Comparator.comparingInt((BranchAccumulator branch) -> branch.appearsInPathCount)
            .reversed()
            .thenComparingInt(CandidateGroupFeatureService::normalizedRepresentativePathRank)
            .thenComparingInt(CandidateGroupFeatureService::normalizedRepresentativeNetIndex)
            .thenComparing(branch -> branch.key.netName)
            .thenComparing(branch -> branch.key.sourcePinName)
            .thenComparing(branch -> branch.key.sinkPinName);
    }

    private static int normalizedRepresentativePathRank(BranchAccumulator branch) {
        return branch.representativePathRank == Integer.MAX_VALUE
            ? 0
            : branch.representativePathRank;
    }

    private static int normalizedRepresentativeNetIndex(BranchAccumulator branch) {
        return branch.representativeNetIndex == Integer.MAX_VALUE
            ? 0
            : branch.representativeNetIndex;
    }

    private static RouteBranchComputation computeRouteBranchEvidence(
        Design design,
        GroupMapping group,
        BranchAccumulator branch,
        Map<Net, RoutedNetGraph> routedNetGraphs,
        int maxNetPipsForBranchGeometry,
        int maxBranchWalkPips
    ) {
        BranchKey key = branch.key;
        Net net = group.resolvedNetsByName.get(key.netName);
        if (net == null) {
            return RouteBranchComputation.diagnostic(
                routeDiagnostic(group, branch, "net_not_resolved")
            );
        }
        RoutePinResolution sourcePin = resolveBranchPin(
            design,
            net,
            group,
            key.sourcePinName,
            true
        );
        if (sourcePin.sitePin == null) {
            return RouteBranchComputation.diagnostic(
                routeDiagnostic(group, branch, "source_" + sourcePin.reason)
            );
        }
        RoutePinResolution sinkPin = resolveBranchPin(
            design,
            net,
            group,
            key.sinkPinName,
            false
        );
        if (sinkPin.sitePin == null) {
            return RouteBranchComputation.diagnostic(
                routeDiagnostic(group, branch, "sink_" + sinkPin.reason)
            );
        }
        Tile sourceTile = sourcePin.sitePin.getTile();
        if (sourceTile == null) {
            return RouteBranchComputation.diagnostic(
                routeDiagnostic(group, branch, "source_pin_tile_unavailable")
            );
        }
        Tile sinkTile = sinkPin.sitePin.getTile();
        if (sinkTile == null) {
            return RouteBranchComputation.diagnostic(
                routeDiagnostic(group, branch, "sink_pin_tile_unavailable")
            );
        }

        int fanout = Math.max(0, net.getFanOut());
        boolean clockLike = net.isClockNet();
        List<PIP> pips = net.getPIPs();
        int netPipCount = pips == null ? 0 : pips.size();
        if (pips == null || pips.isEmpty()) {
            Set<String> routeTileKeys = new LinkedHashSet<>();
            routeTileKeys.add(tileKey(sourceTile));
            routeTileKeys.add(tileKey(sinkTile));
            int directDistance = sourceTile.getManhattanDistance(sinkTile);
            return RouteBranchComputation.evidence(
                new RouteBranchEvidence(
                    key.netName,
                    key.sourcePinName,
                    key.sinkPinName,
                    fanout,
                    branch.appearsInPathCount,
                    branch.representativePathRank,
                    normalizedRepresentativeNetIndex(branch),
                    0,
                    directDistance,
                    1.0,
                    sortedList(routeTileKeys),
                    Collections.emptyList(),
                    Collections.emptyMap(),
                    clockLike,
                    sourcePin.mode,
                    sinkPin.mode,
                    "full",
                    "full",
                    netPipCount,
                    maxNetPipsForBranchGeometry,
                    maxBranchWalkPips
                )
            );
        }
        if (netPipCount > maxNetPipsForBranchGeometry) {
            RouteBranchGeometryFallback fallback = routeGeometryFallback(
                key,
                branch,
                fanout,
                clockLike,
                sourcePin.mode,
                sinkPin.mode,
                sourceTile,
                sinkTile,
                netPipCount,
                maxNetPipsForBranchGeometry,
                maxBranchWalkPips,
                0,
                "net_pip_limited",
                "net_pip_limit_exceeded"
            );
            RouteBranchDiagnostic diagnostic = routeDiagnostic(
                group,
                branch,
                "net_pip_limit_exceeded",
                netPipCount,
                maxNetPipsForBranchGeometry,
                maxBranchWalkPips,
                0
            );
            return RouteBranchComputation.fallback(fallback, diagnostic);
        }

        RoutedNetGraph graph = routedNetGraphs.computeIfAbsent(net, RoutedNetGraph::new);
        if (graph.ambiguous) {
            return RouteBranchComputation.diagnostic(
                routeDiagnostic(group, branch, "ambiguous_routed_graph")
            );
        }
        Node sourceNode = sourcePin.sitePin.getConnectedNode();
        if (sourceNode == null) {
            return RouteBranchComputation.diagnostic(
                routeDiagnostic(group, branch, "source_connected_node_unavailable")
            );
        }
        Node sinkNode = sinkPin.sitePin.getConnectedNode();
        if (sinkNode == null) {
            return RouteBranchComputation.diagnostic(
                routeDiagnostic(group, branch, "sink_connected_node_unavailable")
            );
        }
        BranchWalk walk = routedBranchWalk(graph, sourceNode, sinkNode, maxBranchWalkPips);
        if (walk == null) {
            return RouteBranchComputation.diagnostic(
                routeDiagnostic(group, branch, "branch_walk_unavailable")
            );
        }
        if (walk.limited) {
            RouteBranchGeometryFallback fallback = routeGeometryFallback(
                key,
                branch,
                fanout,
                clockLike,
                sourcePin.mode,
                sinkPin.mode,
                sourceTile,
                sinkTile,
                netPipCount,
                maxNetPipsForBranchGeometry,
                maxBranchWalkPips,
                walk.pips.size(),
                "branch_walk_limited",
                walk.reason
            );
            RouteBranchDiagnostic diagnostic = routeDiagnostic(
                group,
                branch,
                "branch_walk_pip_limit_exceeded",
                netPipCount,
                maxNetPipsForBranchGeometry,
                maxBranchWalkPips,
                walk.pips.size()
            );
            return RouteBranchComputation.fallback(fallback, diagnostic);
        }

        Set<String> routeTileKeys = new LinkedHashSet<>();
        routeTileKeys.add(tileKey(sourceTile));
        routeTileKeys.add(tileKey(sinkTile));
        Set<String> routePipKeys = new LinkedHashSet<>();
        Map<String, Coordinate> routePipCoordinatesByKey = new LinkedHashMap<>();
        for (Node node : walk.nodes) {
            Tile tile = node == null ? null : node.getTile();
            if (tile != null) {
                routeTileKeys.add(tileKey(tile));
            }
        }
        for (PIP pip : walk.pips) {
            String pipKey = pipKey(pip);
            routePipKeys.add(pipKey);
            Tile tile = pip.getTile();
            if (tile != null) {
                routeTileKeys.add(tileKey(tile));
                routePipCoordinatesByKey.put(pipKey, coordinateFromTile(tile));
            }
        }
        int directDistance = sourceTile.getManhattanDistance(sinkTile);
        int routedLength = walk.routedPathLength;
        double detourRatio =
            routedLength == 0
                ? 1.0
                : Math.max(1.0, (double) routedLength / (double) Math.max(1, directDistance));
        return RouteBranchComputation.evidence(
            new RouteBranchEvidence(
                key.netName,
                key.sourcePinName,
                key.sinkPinName,
                fanout,
                branch.appearsInPathCount,
                branch.representativePathRank,
                normalizedRepresentativeNetIndex(branch),
                routedLength,
                directDistance,
                detourRatio,
                sortedList(routeTileKeys),
                sortedList(routePipKeys),
                sortedCoordinateMap(routePipCoordinatesByKey),
                clockLike,
                sourcePin.mode,
                sinkPin.mode,
                "full",
                "full",
                netPipCount,
                maxNetPipsForBranchGeometry,
                maxBranchWalkPips
            )
        );
    }

    private RoutePressureSummary routePressureForCheckpoint(
        Design design,
        Path checkpointPath,
        long byteCount,
        String sha256,
        EnrichmentOptions options
    ) {
        RoutePressureCacheKey key = new RoutePressureCacheKey(
            checkpointPath.toAbsolutePath().normalize().toString(),
            byteCount,
            sha256.toLowerCase(Locale.ROOT),
            options.routePressureWindowWidth,
            options.routePressureWindowHeight,
            options.maxRoutePressureRegions,
            ROUTE_PRESSURE_MODE
        );
        RoutePressureSummary cached = routePressureCache.get(key);
        if (cached != null) {
            return cached.copyForCacheHit();
        }
        RoutePressureSummary computed = computeRoutePressure(design, options);
        computed.cacheKey = key;
        computed.cacheStatus = "computed";
        computed.cacheLookupStatus = "miss";
        computed.cacheReused = false;
        computed.scope = ROUTE_PRESSURE_SCOPE;
        computed.mode = ROUTE_PRESSURE_MODE;
        computed.status = computed.computed ? "computed" : "unavailable";
        routePressureCache.put(key, computed.copyForCacheStorage());
        return computed;
    }

    private static RoutePressureSummary computeRoutePressure(
        Design design,
        EnrichmentOptions options
    ) {
        RoutePressureSummary summary = new RoutePressureSummary();
        summary.windowWidth = options.routePressureWindowWidth;
        summary.windowHeight = options.routePressureWindowHeight;
        summary.maxRegions = options.maxRoutePressureRegions;
        Map<WindowKey, PressureWindowAccumulator> windows = new HashMap<>();
        for (Net net : design.getNets()) {
            if (net == null) {
                continue;
            }
            summary.totalNetsVisited++;
            String netName = net.getName();
            if (netName == null || netName.isBlank()) {
                netName = "<unnamed_net_" + summary.totalNetsVisited + ">";
            }
            List<PIP> pips = net.getPIPs();
            if (pips == null || pips.isEmpty()) {
                continue;
            }
            summary.routedNetsWithPips++;
            for (PIP pip : pips) {
                if (pip == null) {
                    continue;
                }
                Tile tile = pip.getTile();
                if (tile == null) {
                    summary.skippedPipsWithoutTile++;
                    continue;
                }
                summary.routedPipsConsidered++;
                int x = tile.getColumn();
                int y = tile.getRow();
                int minWindowX = Math.max(0, x - options.routePressureWindowWidth + 1);
                int minWindowY = Math.max(0, y - options.routePressureWindowHeight + 1);
                for (int xmin = minWindowX; xmin <= x; xmin++) {
                    for (int ymin = minWindowY; ymin <= y; ymin++) {
                        WindowKey key = new WindowKey(xmin, ymin);
                        PressureWindowAccumulator accumulator = windows.get(key);
                        if (accumulator == null) {
                            accumulator = new PressureWindowAccumulator(key);
                            windows.put(key, accumulator);
                        }
                        accumulator.usedPips++;
                        accumulator.netNames.add(netName);
                    }
                }
            }
        }
        summary.candidateWindowCount = windows.size();
        if (summary.routedPipsConsidered <= 0) {
            summary.computed = false;
            summary.reason =
                summary.skippedPipsWithoutTile > 0
                    ? "tile_coordinates_unavailable"
                    : "no_routed_pips";
            return summary;
        }
        summary.computed = true;
        List<PressureWindowAccumulator> accumulators = new ArrayList<>(windows.values());
        accumulators.sort(
            Comparator.comparingInt((PressureWindowAccumulator accumulator) -> accumulator.usedPips)
                .reversed()
                .thenComparing(
                    Comparator.comparingInt(
                        (PressureWindowAccumulator accumulator) -> accumulator.netNames.size()
                    ).reversed()
                )
                .thenComparingInt(accumulator -> accumulator.key.xmin)
                .thenComparingInt(accumulator -> accumulator.key.ymin)
        );
        int limit = Math.min(options.maxRoutePressureRegions, accumulators.size());
        for (int index = 0; index < limit; index++) {
            PressureWindowAccumulator accumulator = accumulators.get(index);
            BBox bbox = new BBox();
            bbox.include(accumulator.key.xmin, accumulator.key.ymin);
            bbox.include(
                accumulator.key.xmin + options.routePressureWindowWidth - 1,
                accumulator.key.ymin + options.routePressureWindowHeight - 1
            );
            summary.topRegions.add(
                new PressureRegion(
                    "rw_pressure_" + index,
                    bbox,
                    accumulator.usedPips,
                    accumulator.netNames.size()
                )
            );
        }
        return summary;
    }

    private static OverlapResult computeCongestionAndPressureOverlap(
        GroupMapping group,
        RouteBranchResult routeBranches,
        VivadoCongestionSummary vivadoCongestion,
        RoutePressureSummary routePressure,
        EnrichmentOptions options
    ) {
        OverlapResult result = new OverlapResult();
        result.maxOverlapRegionsPerGroup = options.maxOverlapRegionsPerGroup;
        Map<String, Coordinate> groupPips = new LinkedHashMap<>();
        Map<String, Coordinate> worstPathPips = new LinkedHashMap<>();
        int bestRepresentativeRank = Integer.MAX_VALUE;
        for (RouteBranchEvidence branch : routeBranches.branches) {
            for (Map.Entry<String, Coordinate> entry : branch.routePipCoordinatesByKey.entrySet()) {
                groupPips.putIfAbsent(entry.getKey(), entry.getValue());
            }
            bestRepresentativeRank = Math.min(bestRepresentativeRank, branch.representativePathRank);
        }
        if (bestRepresentativeRank < Integer.MAX_VALUE) {
            for (RouteBranchEvidence branch : routeBranches.branches) {
                if (branch.representativePathRank == bestRepresentativeRank) {
                    for (
                        Map.Entry<String, Coordinate> entry :
                        branch.routePipCoordinatesByKey.entrySet()
                    ) {
                        worstPathPips.putIfAbsent(entry.getKey(), entry.getValue());
                    }
                }
            }
        }
        result.totalGroupRoutePipsConsidered = groupPips.size();
        result.totalWorstPathRoutePipsConsidered = worstPathPips.size();
        result.worstPathRoutePipSetSource =
            worstPathPips.isEmpty()
                ? "unavailable"
                : "emitted_route_branches_with_lowest_representative_path_rank";
        if (groupPips.isEmpty()) {
            result.diagnostics.add(
                new OverlapDiagnostic(
                    group.input.candidateGroupId,
                    "route_pips",
                    "group_route_pips_unavailable"
                )
            );
        }
        if (worstPathPips.isEmpty()) {
            result.diagnostics.add(
                new OverlapDiagnostic(
                    group.input.candidateGroupId,
                    "worst_path_route_pips",
                    "representative_worst_path_route_pips_unavailable"
                )
            );
        }

        List<Coordinate> cellCoordinates = new ArrayList<>();
        for (Cell cell : group.resolvedCellsByName.values()) {
            Tile tile = cell.getTile();
            if (tile != null) {
                cellCoordinates.add(coordinateFromTile(tile));
            }
        }
        result.resolvedCellCoordinateCount = cellCoordinates.size();
        if (cellCoordinates.isEmpty()) {
            result.diagnostics.add(
                new OverlapDiagnostic(
                    group.input.candidateGroupId,
                    "cell_tiles",
                    "group_cell_coordinates_unavailable"
                )
            );
        }

        result.vivadoCollected = vivadoCongestion.collected;
        result.vivadoReason = vivadoCongestion.reason;
        if (vivadoCongestion.collected) {
            for (VivadoCongestionArea area : vivadoCongestion.areas) {
                int pipsInside = countCoordinatesInside(groupPips, area.bbox);
                int cellsInside = countCoordinatesInside(cellCoordinates, area.bbox);
                if (pipsInside <= 0 && cellsInside <= 0) {
                    continue;
                }
                double fraction =
                    groupPips.isEmpty()
                        ? 0.0
                        : (double) pipsInside / (double) groupPips.size();
                result.vivadoAreas.add(
                    new VivadoOverlapArea(
                        area.areaId,
                        area.level,
                        area.direction,
                        clamp01(fraction),
                        cellsInside,
                        pipsInside
                    )
                );
            }
        }

        result.routePressureComputed = routePressure.computed;
        result.routePressureReason = routePressure.reason;
        result.routePressureScope = routePressure.scope;
        result.routePressureMode = routePressure.mode;
        result.routePressureCacheStatus = routePressure.cacheStatus;
        result.routePressureCacheLookupStatus = routePressure.cacheLookupStatus;
        result.routePressureCacheReused = routePressure.cacheReused;
        if (routePressure.computed) {
            for (PressureRegion region : routePressure.topRegions) {
                int groupPipsInside = countCoordinatesInside(groupPips, region.bbox);
                if (groupPipsInside <= 0) {
                    continue;
                }
                int worstPipsInside = countCoordinatesInside(worstPathPips, region.bbox);
                double fraction =
                    worstPathPips.isEmpty()
                        ? 0.0
                        : (double) worstPipsInside / (double) worstPathPips.size();
                result.pressureRegions.add(
                    new PressureOverlapRegion(
                        region.regionId,
                        groupPipsInside,
                        clamp01(fraction)
                    )
                );
            }
        }
        sortAndCapOverlap(result);
        return result;
    }

    private static int countCoordinatesInside(Map<String, Coordinate> coordinates, BBox bbox) {
        int count = 0;
        for (Coordinate coordinate : coordinates.values()) {
            if (bbox.contains(coordinate)) {
                count++;
            }
        }
        return count;
    }

    private static int countCoordinatesInside(List<Coordinate> coordinates, BBox bbox) {
        int count = 0;
        for (Coordinate coordinate : coordinates) {
            if (bbox.contains(coordinate)) {
                count++;
            }
        }
        return count;
    }

    private static void sortAndCapOverlap(OverlapResult result) {
        result.vivadoAreas.sort(
            Comparator.comparingInt((VivadoOverlapArea area) -> area.numPathRoutePipsInside)
                .reversed()
                .thenComparing(
                    Comparator.comparingInt(
                        (VivadoOverlapArea area) -> area.numPathCellsInside
                    ).reversed()
                )
                .thenComparing(area -> area.areaId)
        );
        if (result.vivadoAreas.size() > result.maxOverlapRegionsPerGroup) {
            result.vivadoAreas.subList(
                result.maxOverlapRegionsPerGroup,
                result.vivadoAreas.size()
            ).clear();
        }
        result.pressureRegions.sort(
            Comparator.comparingInt(
                (PressureOverlapRegion region) -> region.pathGroupPipsInsideRegion
            )
                .reversed()
                .thenComparing(region -> region.regionId)
        );
        if (result.pressureRegions.size() > result.maxOverlapRegionsPerGroup) {
            result.pressureRegions.subList(
                result.maxOverlapRegionsPerGroup,
                result.pressureRegions.size()
            ).clear();
        }
        result.diagnostics.sort(
            Comparator.comparing((OverlapDiagnostic diagnostic) -> diagnostic.candidateGroupId)
                .thenComparing(diagnostic -> diagnostic.field)
                .thenComparing(diagnostic -> diagnostic.reason)
        );
    }

    private static RouteBranchDiagnostic routeDiagnostic(
        GroupMapping group,
        BranchAccumulator branch,
        String reason
    ) {
        return new RouteBranchDiagnostic(
            group.input.candidateGroupId,
            branch.key.netName,
            branch.key.sourcePinName,
            branch.key.sinkPinName,
            reason,
            true,
            branch.appearsInPathCount,
            branch.representativePathRank == Integer.MAX_VALUE
                ? 0
                : branch.representativePathRank,
            normalizedRepresentativeNetIndex(branch)
        );
    }

    private static RouteBranchDiagnostic routeDiagnostic(
        GroupMapping group,
        BranchAccumulator branch,
        String reason,
        int netPipCount,
        int maxNetPipsForBranchGeometry,
        int maxBranchWalkPips,
        int visitedWalkPipCount
    ) {
        return new RouteBranchDiagnostic(
            group.input.candidateGroupId,
            branch.key.netName,
            branch.key.sourcePinName,
            branch.key.sinkPinName,
            reason,
            true,
            branch.appearsInPathCount,
            branch.representativePathRank == Integer.MAX_VALUE
                ? 0
                : branch.representativePathRank,
            normalizedRepresentativeNetIndex(branch),
            netPipCount,
            maxNetPipsForBranchGeometry,
            maxBranchWalkPips,
            visitedWalkPipCount
        );
    }

    private static RouteBranchGeometryFallback routeGeometryFallback(
        BranchKey key,
        BranchAccumulator branch,
        int fanout,
        boolean clockLike,
        String sourcePinResolutionMode,
        String sinkPinResolutionMode,
        Tile sourceTile,
        Tile sinkTile,
        int netPipCount,
        int maxNetPipsForBranchGeometry,
        int maxBranchWalkPips,
        int visitedWalkPipCount,
        String routeGeometryStatus,
        String reason
    ) {
        Set<String> endpointTileKeys = new LinkedHashSet<>();
        endpointTileKeys.add(tileKey(sourceTile));
        endpointTileKeys.add(tileKey(sinkTile));
        return new RouteBranchGeometryFallback(
            key.netName,
            key.sourcePinName,
            key.sinkPinName,
            fanout,
            branch.appearsInPathCount,
            normalizedRepresentativePathRank(branch),
            normalizedRepresentativeNetIndex(branch),
            sourceTile.getManhattanDistance(sinkTile),
            sortedList(endpointTileKeys),
            clockLike,
            sourcePinResolutionMode,
            sinkPinResolutionMode,
            netPipCount,
            maxNetPipsForBranchGeometry,
            maxBranchWalkPips,
            visitedWalkPipCount,
            routeGeometryStatus,
            reason
        );
    }

    private static RoutePinResolution resolveBranchPin(
        Design design,
        Net net,
        GroupMapping group,
        String pinName,
        boolean wantOutPin
    ) {
        if (pinName == null || pinName.isBlank()) {
            return new RoutePinResolution(null, "pin_not_resolved", "empty_pin_name");
        }
        SitePinInst mapped = group.resolvedPinsByName.get(pinName);
        if (mapped != null && isNetPin(net, mapped) && mapped.isOutPin() == wantOutPin) {
            return new RoutePinResolution(mapped, "", "mapping_bridge_exact_pin");
        }
        SitePinInst fromVivado = sitePinFromVivadoPinOnNet(design, net, pinName, wantOutPin);
        if (fromVivado != null) {
            return new RoutePinResolution(fromVivado, "", "net_specific_logical_pin");
        }
        UniquePinResolution uniqueCellPin = uniqueSitePinForCellOnNet(
            design,
            net,
            pinName,
            wantOutPin
        );
        if (uniqueCellPin.sitePin != null) {
            return new RoutePinResolution(uniqueCellPin.sitePin, "", "unique_cell_net_pin");
        }
        if (uniqueCellPin.reason != null) {
            return new RoutePinResolution(null, uniqueCellPin.reason, "unresolved");
        }
        if (mapped == null) {
            return new RoutePinResolution(null, "pin_not_resolved", "unresolved");
        }
        if (mapped.isOutPin() != wantOutPin) {
            return new RoutePinResolution(null, "pin_direction_mismatch", "unresolved");
        }
        return new RoutePinResolution(null, "pin_not_on_branch_net", "unresolved");
    }

    private static SitePinInst sitePinFromVivadoPinOnNet(
        Design design,
        Net net,
        String pinName,
        boolean wantOutPin
    ) {
        String cellName = cellNameFromPin(pinName);
        String logicalPinName = logicalPinNameFromPin(pinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell != null && logicalPinName != null) {
            SitePinInst fromCell = safeSitePinFromLogicalPin(cell, logicalPinName);
            if (isUsableNetPin(net, fromCell, wantOutPin)) {
                return fromCell;
            }
            SitePinInst fromPhysical = sitePinFromPhysicalMapping(cell, logicalPinName);
            if (isUsableNetPin(net, fromPhysical, wantOutPin)) {
                return fromPhysical;
            }
        }
        Tile tile = cell == null ? null : cell.getTile();
        for (SitePinInst candidate : net.getPins()) {
            if (!isUsableNetPin(net, candidate, wantOutPin)) {
                continue;
            }
            if (tile != null && tile.equals(candidate.getTile())) {
                if (
                    logicalPinName == null
                        || logicalPinName.equals(candidate.getName())
                        || logicalPinName.equals(candidate.getSitePinName())
                ) {
                    return candidate;
                }
            }
        }
        return null;
    }

    private static UniquePinResolution uniqueSitePinForCellOnNet(
        Design design,
        Net net,
        String vivadoPinName,
        boolean wantOutPin
    ) {
        String cellName = cellNameFromPin(vivadoPinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell == null || cell.getSiteInst() == null) {
            return new UniquePinResolution(null, null);
        }
        SitePinInst match = null;
        for (SitePinInst candidate : net.getPins()) {
            if (
                cell.getSiteInst().equals(candidate.getSiteInst())
                    && candidate.isOutPin() == wantOutPin
            ) {
                if (match != null && !match.equals(candidate)) {
                    return new UniquePinResolution(null, "ambiguous_cell_net_pin");
                }
                match = candidate;
            }
        }
        return new UniquePinResolution(match, null);
    }

    private static boolean isUsableNetPin(Net net, SitePinInst pin, boolean wantOutPin) {
        return isNetPin(net, pin) && pin.isOutPin() == wantOutPin;
    }

    private static boolean isNetPin(Net net, SitePinInst pin) {
        return net != null && pin != null && net.equals(pin.getNet());
    }

    private static String logicalPinNameFromPin(String pinName) {
        if (pinName == null) {
            return null;
        }
        int slashIndex = pinName.lastIndexOf('/');
        if (slashIndex <= 0 || slashIndex == pinName.length() - 1) {
            return null;
        }
        return pinName.substring(slashIndex + 1);
    }

    private static BranchWalk routedBranchWalk(
        RoutedNetGraph graph,
        Node sourceNode,
        Node sinkNode,
        int maxBranchWalkPips
    ) {
        if (sourceNode == null || sinkNode == null || graph.ambiguous) {
            return null;
        }
        if (sourceNode.equals(sinkNode)) {
            List<Node> nodes = new ArrayList<>();
            nodes.add(sourceNode);
            return BranchWalk.full(Collections.emptyList(), nodes, 0);
        }
        int routedPathLength = 0;
        Node currentNode = sinkNode;
        Set<Node> visited = new HashSet<>();
        List<PIP> pips = new ArrayList<>();
        List<Node> nodes = new ArrayList<>();
        nodes.add(currentNode);
        while (!currentNode.equals(sourceNode)) {
            if (pips.size() >= maxBranchWalkPips) {
                return BranchWalk.limited(
                    pips,
                    nodes,
                    routedPathLength,
                    "branch_walk_pip_limit_exceeded"
                );
            }
            if (!visited.add(currentNode)) {
                return null;
            }
            BranchStep step = graph.upstreamByDownstream.get(currentNode);
            if (step == null) {
                return null;
            }
            Node upstreamNode = step.upstreamNode;
            if (
                upstreamNode == null
                    || currentNode.getTile() == null
                    || upstreamNode.getTile() == null
            ) {
                return null;
            }
            routedPathLength += currentNode.getTile().getManhattanDistance(upstreamNode.getTile());
            pips.add(step.pip);
            currentNode = upstreamNode;
            nodes.add(currentNode);
        }
        return BranchWalk.full(pips, nodes, routedPathLength);
    }

    private static PinResolution resolvePin(Design design, String pinName) {
        if (pinName == null || pinName.isBlank()) {
            return new PinResolution(null, "pin_name_empty");
        }
        int slashIndex = pinName.lastIndexOf('/');
        if (slashIndex <= 0 || slashIndex == pinName.length() - 1) {
            return new PinResolution(null, "top_level_or_pseudo_pin");
        }
        String cellName = pinName.substring(0, slashIndex);
        String logicalPinName = pinName.substring(slashIndex + 1);
        Cell cell = design.getCell(cellName);
        if (cell == null) {
            return new PinResolution(null, "cell_not_found_for_pin");
        }
        if (cell.getSiteInst() == null) {
            return new PinResolution(null, "cell_unplaced_for_pin");
        }
        SitePinInst pin = safeSitePinFromLogicalPin(cell, logicalPinName);
        if (pin != null) {
            return new PinResolution(pin, "");
        }
        pin = sitePinFromPhysicalMapping(cell, logicalPinName);
        if (pin != null) {
            return new PinResolution(pin, "");
        }
        return new PinResolution(null, "pin_mapping_not_found");
    }

    private static SitePinInst safeSitePinFromLogicalPin(Cell cell, String logicalPinName) {
        try {
            return cell.getSitePinFromLogicalPin(logicalPinName, Collections.emptyList());
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static SitePinInst sitePinFromPhysicalMapping(Cell cell, String logicalPinName) {
        SiteInst siteInst = cell.getSiteInst();
        if (siteInst == null) {
            return null;
        }
        String physicalPinName;
        try {
            physicalPinName = cell.getPhysicalPinMapping(logicalPinName);
        } catch (RuntimeException ignored) {
            physicalPinName = null;
        }
        if (physicalPinName != null && !physicalPinName.isBlank()) {
            SitePinInst pin = siteInst.getSitePinInst(physicalPinName);
            if (pin != null) {
                return pin;
            }
            pin = sitePinFromSiteWireName(cell, safeSiteWireNameFromPhysicalPin(cell, physicalPinName));
            if (pin != null) {
                return pin;
            }
            pin = sitePinFromSiteWireNet(cell, safeSiteWireNameFromPhysicalPin(cell, physicalPinName));
            if (pin != null) {
                return pin;
            }
        }
        SitePinInst pin = sitePinFromSiteWireName(cell, safeSiteWireNameFromLogicalPin(cell, logicalPinName));
        if (pin != null) {
            return pin;
        }
        pin = sitePinFromSiteWireNet(cell, safeSiteWireNameFromLogicalPin(cell, logicalPinName));
        if (pin != null) {
            return pin;
        }
        try {
            for (String sitePinName : cell.getAllCorrespondingSitePinNames(logicalPinName)) {
                pin = siteInst.getSitePinInst(sitePinName);
                if (pin != null) {
                    return pin;
                }
            }
        } catch (RuntimeException ignored) {
            return null;
        }
        return null;
    }

    private static SitePinInst sitePinFromSiteWireName(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null || siteWireName.isBlank()) {
            return null;
        }
        return cell.getSiteInst().getSitePinInst(siteWireName);
    }

    private static SitePinInst sitePinFromSiteWireNet(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null || siteWireName.isBlank()) {
            return null;
        }
        Net net = cell.getSiteInst().getNetFromSiteWire(siteWireName);
        if (net == null) {
            return null;
        }
        SitePinInst match = null;
        for (SitePinInst candidate : cell.getSiteInst().getSitePinInsts()) {
            if (!net.equals(candidate.getNet())) {
                continue;
            }
            if (match != null) {
                return null;
            }
            match = candidate;
        }
        return match;
    }

    private static String safeSiteWireNameFromPhysicalPin(Cell cell, String physicalPinName) {
        try {
            return cell.getSiteWireNameFromPhysicalPin(physicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static String safeSiteWireNameFromLogicalPin(Cell cell, String logicalPinName) {
        try {
            return cell.getSiteWireNameFromLogicalPin(logicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static void includeCellPlacement(GroupMapping result, Cell cell) {
        Site site = cell.getSite();
        if (site != null && site.getName() != null && !site.getName().isBlank()) {
            result.siteNames.add(site.getName());
        }
        Tile tile = cell.getTile();
        if (tile != null && tile.getName() != null && !tile.getName().isBlank()) {
            result.tileNames.add(tile.getName());
        }
    }

    private static void includeSitePin(GroupMapping result, SitePinInst pin) {
        Site site = pin.getSite();
        if (site != null && site.getName() != null && !site.getName().isBlank()) {
            result.siteNames.add(site.getName());
        }
        Tile tile = pin.getTile();
        if (tile != null && tile.getName() != null && !tile.getName().isBlank()) {
            result.tileNames.add(tile.getName());
        }
    }

    private static void includeNetRoute(GroupMapping result, Net net) {
        List<PIP> pips = net.getPIPs();
        if (pips == null || pips.isEmpty()) {
            return;
        }
        result.netsWithPips.add(net.getName());
        for (PIP pip : pips) {
            result.routePipKeys.add(pipKey(pip));
            Tile tile = pip.getTile();
            if (tile != null && tile.getName() != null && !tile.getName().isBlank()) {
                result.routeTileNames.add(tile.getName());
                result.tileNames.add(tile.getName());
            }
        }
    }

    private static String tileKey(Tile tile) {
        return tile.getName() == null ? "<no-tile>" : tile.getName();
    }

    private static String pipKey(PIP pip) {
        Tile tile = pip.getTile();
        String tileName = tile == null ? "<no-tile>" : tile.getName();
        return tileName + ":" + pip.getStartWireIndex() + "->" + pip.getEndWireIndex();
    }

    private static Coordinate coordinateFromSitePin(SitePinInst pin) {
        Tile tile = pin.getTile();
        return tile == null ? null : coordinateFromTile(tile);
    }

    private static Coordinate coordinateFromTile(Tile tile) {
        return new Coordinate(tile.getColumn(), tile.getRow());
    }

    private static List<String> endpointPinNames(GroupInput input) {
        List<String> values = new ArrayList<>();
        values.add(input.firstDataSourcePin);
        values.addAll(input.timingEndpointPins);
        values.addAll(input.captureDataPins);
        return uniqueOrdered(values);
    }

    private static List<String> captureEndpointPinNames(GroupInput input) {
        List<String> values = new ArrayList<>();
        values.addAll(input.timingEndpointPins);
        values.addAll(input.captureDataPins);
        return uniqueOrdered(values);
    }

    private static Set<String> endpointCellNames(GroupInput input) {
        Set<String> result = new LinkedHashSet<>();
        for (String pinName : endpointPinNames(input)) {
            String cellName = cellNameFromPin(pinName);
            if (cellName != null && !cellName.isBlank()) {
                result.add(cellName);
            }
        }
        return result;
    }

    private static String cellNameFromPin(String pinName) {
        if (pinName == null) {
            return null;
        }
        int slashIndex = pinName.lastIndexOf('/');
        if (slashIndex <= 0) {
            return null;
        }
        return pinName.substring(0, slashIndex);
    }

    private static double maxManhattanDistance(List<Coordinate> coordinates) {
        if (coordinates.size() < 2) {
            return 0.0;
        }
        double max = 0.0;
        for (int left = 0; left < coordinates.size(); left++) {
            for (int right = left + 1; right < coordinates.size(); right++) {
                max = Math.max(max, manhattanDistance(coordinates.get(left), coordinates.get(right)));
            }
        }
        return max;
    }

    private static double manhattanDistance(Coordinate left, Coordinate right) {
        return Math.abs(left.x - right.x) + Math.abs(left.y - right.y);
    }

    private static double euclideanDistance(Coordinate left, Coordinate right) {
        double dx = left.x - right.x;
        double dy = left.y - right.y;
        return Math.sqrt(dx * dx + dy * dy);
    }

    private static double projectionFraction(
        Coordinate launch,
        double dx,
        double dy,
        double lengthSquared,
        Coordinate point
    ) {
        if (lengthSquared == 0.0) {
            return 0.5;
        }
        return ((point.x - launch.x) * dx + (point.y - launch.y) * dy) / lengthSquared;
    }

    private static double clamp01(double value) {
        if (value < 0.0) {
            return 0.0;
        }
        if (value > 1.0) {
            return 1.0;
        }
        return value;
    }

    private static String clockRegionName(Cell cell) {
        Tile tile = cell.getTile();
        if (tile != null && tile.getClockRegion() != null) {
            return String.valueOf(tile.getClockRegion());
        }
        Site site = cell.getSite();
        if (site != null && site.getClockRegion() != null) {
            return String.valueOf(site.getClockRegion());
        }
        return null;
    }

    private static boolean isClbLikeSite(Site site) {
        return site != null
            && site.getSiteTypeEnum() != null
            && site.getSiteTypeEnum().name().toUpperCase(Locale.ROOT).contains("SLICE");
    }

    private static String classifyEndpointCell(Cell cell) {
        if (cell == null) {
            return null;
        }
        String primitiveType = cell.getType() == null
            ? ""
            : cell.getType().toUpperCase(Locale.ROOT);
        Site site = cell.getSite();
        String siteType = site == null || site.getSiteTypeEnum() == null
            ? ""
            : site.getSiteTypeEnum().name().toUpperCase(Locale.ROOT);
        String combined = primitiveType + " " + siteType;
        if (combined.contains("URAM")) {
            return "uram";
        }
        if (combined.contains("DSP")) {
            return "dsp";
        }
        if (combined.contains("RAMB") || combined.contains("BRAM") || combined.contains("FIFO")) {
            return "bram";
        }
        if (
            combined.contains("SLICE")
                || combined.contains("LUT")
                || primitiveType.startsWith("FD")
                || combined.contains("CARRY")
                || combined.contains("MUX")
        ) {
            return "clb";
        }
        return null;
    }

    private static Summary summarize(List<GroupMapping> groups) {
        Summary summary = new Summary();
        for (GroupMapping group : groups) {
            if (
                !group.unresolvedPins.isEmpty()
                    || !group.unresolvedCells.isEmpty()
                    || !group.unresolvedNets.isEmpty()
            ) {
                summary.groupsWithUnresolvedObjects++;
            }
            summary.totalUnresolvedPins += group.unresolvedPins.size();
            summary.totalUnresolvedCells += group.unresolvedCells.size();
            summary.totalUnresolvedNets += group.unresolvedNets.size();
        }
        return summary;
    }

    private static List<String> uniqueOrdered(List<String> values) {
        LinkedHashSet<String> unique = new LinkedHashSet<>();
        for (String value : values) {
            if (value != null && !value.isBlank()) {
                unique.add(value);
            }
        }
        return new ArrayList<>(unique);
    }

    private static List<String> sortedList(Set<String> values) {
        List<String> result = new ArrayList<>(values);
        Collections.sort(result);
        return result;
    }

    private static Map<String, Coordinate> sortedCoordinateMap(
        Map<String, Coordinate> coordinatesByKey
    ) {
        List<String> keys = new ArrayList<>(coordinatesByKey.keySet());
        Collections.sort(keys);
        Map<String, Coordinate> result = new LinkedHashMap<>();
        for (String key : keys) {
            result.put(key, coordinatesByKey.get(key));
        }
        return result;
    }

    private static String buildMappingReportFields(
        String targetClock,
        Path checkpointPath,
        long expectedByteCount,
        String expectedSha256,
        List<GroupMapping> groups,
        Summary summary
    ) {
        StringBuilder builder = new StringBuilder();
        appendStringField(builder, "schema_version", MAPPING_SCHEMA_VERSION);
        appendStringField(builder, "source", SOURCE);
        appendStringField(builder, "target_clock", targetClock);
        appendCheckpointIdentity(builder, checkpointPath, expectedByteCount, expectedSha256);
        appendIntField(builder, "candidate_group_count", groups.size());
        appendFieldName(builder, "candidate_groups");
        builder.append("[");
        for (int index = 0; index < groups.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            appendGroup(builder, groups.get(index));
        }
        builder.append("]");
        appendSummary(builder, summary);
        return builder.toString();
    }

    private String buildEnrichmentFields(
        Design design,
        String targetClock,
        Path checkpointPath,
        long expectedByteCount,
        String expectedSha256,
        List<GroupMapping> groups,
        Summary summary,
        String mappingReportFields,
        int highFanoutMin,
        EnrichmentOptions options,
        VivadoCongestionSummary vivadoCongestionSummary
    ) {
        List<GeometryResult> geometries = new ArrayList<>();
        List<RouteBranchResult> routeBranchResults = new ArrayList<>();
        List<FanoutResult> fanoutResults = new ArrayList<>();
        List<OverlapResult> overlapResults = new ArrayList<>();
        Map<Net, RoutedNetGraph> routedNetGraphs = new HashMap<>();
        int groupsWithCompleteEndpointGeometry = 0;
        int groupsWithGeometryDiagnostics = 0;
        int groupsWithRouteBranches = 0;
        int groupsWithHotNets = 0;
        int groupsWithVivadoOverlap = 0;
        int groupsWithRapidWrightPressureOverlap = 0;
        int totalRouteBranches = 0;
        int totalRouteBranchDiagnostics = 0;
        int totalRouteBranchCandidates = 0;
        int groupsWithRouteBranchEvaluationLimit = 0;
        int totalRouteBranchCandidateEvaluationCount = 0;
        int totalRouteBranchCandidatesOmittedBeforeEvaluation = 0;
        int totalRouteBranchComputedBranches = 0;
        int totalRouteBranchComputedOmittedByEmitCap = 0;
        int groupsWithRouteGeometryLimit = 0;
        int totalFullRouteGeometryBranches = 0;
        int totalPartialRouteGeometryBranches = 0;
        int totalNetPipLimitedBranches = 0;
        int totalBranchWalkLimitedBranches = 0;
        int totalRouteGeometryUnavailableBranches = 0;
        int totalRouteBranchDiagnosticsOmittedByCap = 0;
        int totalHotNets = 0;
        int totalFanoutDiagnostics = 0;
        int groupsWithHotNetEvaluationLimit = 0;
        int groupsWithSinkScanLimit = 0;
        int totalHotNetCandidateCount = 0;
        int totalHotNetEvaluationCount = 0;
        int totalHotNetsOmittedBeforeSinkScan = 0;
        int totalComputedHotNetsOmittedByEmitCap = 0;
        int totalSinkScanExactHotNets = 0;
        int totalSinkScanSampledHotNets = 0;
        int totalSinkScanSkippedHotNets = 0;
        int totalSinkScanUnavailableHotNets = 0;
        int totalFanoutDiagnosticsOmittedByCap = 0;
        for (GroupMapping group : groups) {
            GeometryResult geometry = computePlacementGeometry(design, group, options);
            geometries.add(geometry);
            RouteBranchResult routeBranches = computeRouteBranches(
                design,
                group,
                routedNetGraphs,
                options
            );
            routeBranchResults.add(routeBranches);
            FanoutResult fanout = computeFanout(
                group,
                routeBranches,
                highFanoutMin,
                options
            );
            fanoutResults.add(fanout);
            if (geometry.launch != null && geometry.captureCentroid != null) {
                groupsWithCompleteEndpointGeometry++;
            }
            if (!geometry.diagnostics.isEmpty()) {
                groupsWithGeometryDiagnostics++;
            }
            if (!routeBranches.branches.isEmpty()) {
                groupsWithRouteBranches++;
            }
            if (fanout.hotNetCount > 0) {
                groupsWithHotNets++;
            }
            totalRouteBranches += routeBranches.branches.size();
            totalRouteBranchDiagnostics += routeBranches.diagnostics.size();
            totalRouteBranchCandidates += routeBranches.branchCandidateCount;
            if (routeBranches.evaluationLimited()) {
                groupsWithRouteBranchEvaluationLimit++;
            }
            totalRouteBranchCandidateEvaluationCount += routeBranches.candidateEvaluationCount;
            totalRouteBranchCandidatesOmittedBeforeEvaluation += (
                routeBranches.candidateOmittedBeforeEvaluationCount
            );
            totalRouteBranchComputedBranches += routeBranches.computedBranchCount;
            totalRouteBranchComputedOmittedByEmitCap += (
                routeBranches.computedBranchOmittedByEmitCapCount
            );
            if (routeBranches.routeGeometryLimited()) {
                groupsWithRouteGeometryLimit++;
            }
            totalFullRouteGeometryBranches += routeBranches.fullRouteGeometryBranchCount();
            totalPartialRouteGeometryBranches += routeBranches.partialRouteGeometryBranchCount;
            totalNetPipLimitedBranches += routeBranches.netPipLimitedBranchCount;
            totalBranchWalkLimitedBranches += routeBranches.branchWalkLimitedBranchCount;
            totalRouteGeometryUnavailableBranches += (
                routeBranches.routeGeometryUnavailableBranchCount()
            );
            totalRouteBranchDiagnosticsOmittedByCap += (
                routeBranches.diagnosticsOmittedByCapCount
            );
            totalHotNets += fanout.hotNetCount;
            totalFanoutDiagnostics += fanout.diagnostics.size();
            if (fanout.evaluationLimited()) {
                groupsWithHotNetEvaluationLimit++;
            }
            if (fanout.sinkScanLimited()) {
                groupsWithSinkScanLimit++;
            }
            totalHotNetCandidateCount += fanout.hotNetCandidatesCount;
            totalHotNetEvaluationCount += fanout.hotNetEvaluationCount;
            totalHotNetsOmittedBeforeSinkScan += fanout.hotNetOmittedBeforeSinkScanCount;
            totalComputedHotNetsOmittedByEmitCap += (
                fanout.computedHotNetOmittedByEmitCapCount
            );
            totalSinkScanExactHotNets += fanout.sinkScanExactHotNetCount;
            totalSinkScanSampledHotNets += fanout.sinkScanSampledHotNetCount;
            totalSinkScanSkippedHotNets += fanout.sinkScanSkippedHotNetCount;
            totalSinkScanUnavailableHotNets += fanout.sinkScanUnavailableHotNetCount;
            totalFanoutDiagnosticsOmittedByCap += fanout.diagnosticsOmittedByCapCount;
        }
        RoutePressureSummary routePressure = routePressureForCheckpoint(
            design,
            checkpointPath,
            expectedByteCount,
            expectedSha256,
            options
        );
        for (int index = 0; index < groups.size(); index++) {
            OverlapResult overlap = computeCongestionAndPressureOverlap(
                groups.get(index),
                routeBranchResults.get(index),
                vivadoCongestionSummary,
                routePressure,
                options
            );
            overlapResults.add(overlap);
            if (!overlap.vivadoAreas.isEmpty()) {
                groupsWithVivadoOverlap++;
            }
            if (!overlap.pressureRegions.isEmpty()) {
                groupsWithRapidWrightPressureOverlap++;
            }
        }

        StringBuilder builder = new StringBuilder();
        appendStringField(builder, "schema_version", ENRICHMENT_SCHEMA_VERSION);
        appendStringField(builder, "source", SOURCE);
        appendStringField(builder, "target_clock", targetClock);
        appendCheckpointIdentity(builder, checkpointPath, expectedByteCount, expectedSha256);
        appendFieldName(builder, "mapping_report");
        builder.append("{").append(mappingReportFields).append("}");
        appendFieldName(builder, "vivado_congestion_summary");
        appendVivadoCongestionSummary(builder, vivadoCongestionSummary);
        appendFieldName(builder, "rapidwright_routing_pressure_summary");
        appendRoutePressureSummary(builder, routePressure);
        appendFieldName(builder, "route_pressure_diagnostics");
        appendRoutePressureDiagnostics(builder, routePressure);
        appendIntField(builder, "candidate_group_count", groups.size());
        appendFieldName(builder, "candidate_groups");
        builder.append("[");
        for (int index = 0; index < groups.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            appendEnrichmentGroup(
                builder,
                groups.get(index),
                geometries.get(index),
                routeBranchResults.get(index),
                fanoutResults.get(index),
                overlapResults.get(index)
            );
        }
        builder.append("]");
        appendFieldName(builder, "summary");
        builder.append("{");
        appendIntField(builder, "groups_with_unresolved_objects", summary.groupsWithUnresolvedObjects);
        appendIntField(builder, "total_unresolved_pins", summary.totalUnresolvedPins);
        appendIntField(builder, "total_unresolved_cells", summary.totalUnresolvedCells);
        appendIntField(builder, "total_unresolved_nets", summary.totalUnresolvedNets);
        appendIntField(
            builder,
            "groups_with_complete_endpoint_geometry",
            groupsWithCompleteEndpointGeometry
        );
        appendIntField(builder, "groups_with_geometry_diagnostics", groupsWithGeometryDiagnostics);
        appendIntField(builder, "groups_with_route_branches", groupsWithRouteBranches);
        appendIntField(builder, "total_route_branches", totalRouteBranches);
        appendIntField(
            builder,
            "max_emitted_route_branches_per_group",
            options.maxEmittedRouteBranchesPerGroup
        );
        appendIntField(
            builder,
            "route_branch_diagnostic_emit_limit",
            options.routeBranchDiagnosticEmitLimit
        );
        appendIntField(builder, "total_route_branch_candidates", totalRouteBranchCandidates);
        appendIntField(
            builder,
            "route_branch_candidate_evaluation_limit",
            options.routeBranchCandidateEvaluationLimit
        );
        appendIntField(
            builder,
            "groups_with_route_branch_evaluation_limit",
            groupsWithRouteBranchEvaluationLimit
        );
        appendIntField(
            builder,
            "total_route_branch_candidate_evaluation_count",
            totalRouteBranchCandidateEvaluationCount
        );
        appendIntField(
            builder,
            "total_route_branch_candidates_omitted_before_evaluation",
            totalRouteBranchCandidatesOmittedBeforeEvaluation
        );
        appendIntField(
            builder,
            "total_route_branch_computed_branches",
            totalRouteBranchComputedBranches
        );
        appendIntField(
            builder,
            "total_route_branch_computed_omitted_by_emit_cap",
            totalRouteBranchComputedOmittedByEmitCap
        );
        appendIntField(
            builder,
            "max_net_pips_for_branch_geometry",
            options.maxNetPipsForBranchGeometry
        );
        appendIntField(builder, "max_branch_walk_pips", options.maxBranchWalkPips);
        appendIntField(
            builder,
            "groups_with_route_geometry_limit",
            groupsWithRouteGeometryLimit
        );
        appendIntField(
            builder,
            "total_full_route_geometry_branches",
            totalFullRouteGeometryBranches
        );
        appendIntField(
            builder,
            "total_partial_route_geometry_branches",
            totalPartialRouteGeometryBranches
        );
        appendIntField(
            builder,
            "total_net_pip_limited_branches",
            totalNetPipLimitedBranches
        );
        appendIntField(
            builder,
            "total_branch_walk_limited_branches",
            totalBranchWalkLimitedBranches
        );
        appendIntField(
            builder,
            "total_route_geometry_unavailable_branches",
            totalRouteGeometryUnavailableBranches
        );
        appendIntField(builder, "total_route_branch_diagnostics", totalRouteBranchDiagnostics);
        appendIntField(
            builder,
            "total_route_branch_diagnostics_omitted_by_cap",
            totalRouteBranchDiagnosticsOmittedByCap
        );
        appendIntField(builder, "groups_with_hot_fanout_nets", groupsWithHotNets);
        appendIntField(builder, "total_hot_fanout_nets", totalHotNets);
        appendIntField(
            builder,
            "max_emitted_hot_nets_per_group",
            options.maxEmittedHotNetsPerGroup
        );
        appendIntField(
            builder,
            "fanout_diagnostic_emit_limit",
            options.fanoutDiagnosticEmitLimit
        );
        appendIntField(builder, "total_fanout_diagnostics", totalFanoutDiagnostics);
        appendIntField(builder, "hot_net_evaluation_limit", options.hotNetEvaluationLimit);
        appendIntField(builder, "max_hot_net_sink_pins", options.maxHotNetSinkPins);
        appendIntField(
            builder,
            "groups_with_hot_net_evaluation_limit",
            groupsWithHotNetEvaluationLimit
        );
        appendIntField(builder, "groups_with_sink_scan_limit", groupsWithSinkScanLimit);
        appendIntField(builder, "total_hot_net_candidates", totalHotNetCandidateCount);
        appendIntField(
            builder,
            "total_hot_net_evaluation_count",
            totalHotNetEvaluationCount
        );
        appendIntField(
            builder,
            "total_hot_nets_omitted_before_sink_scan",
            totalHotNetsOmittedBeforeSinkScan
        );
        appendIntField(
            builder,
            "total_computed_hot_nets_omitted_by_emit_cap",
            totalComputedHotNetsOmittedByEmitCap
        );
        appendIntField(
            builder,
            "total_sink_scan_exact_hot_nets",
            totalSinkScanExactHotNets
        );
        appendIntField(
            builder,
            "total_sink_scan_sampled_hot_nets",
            totalSinkScanSampledHotNets
        );
        appendIntField(
            builder,
            "total_sink_scan_skipped_hot_nets",
            totalSinkScanSkippedHotNets
        );
        appendIntField(
            builder,
            "total_sink_scan_unavailable_hot_nets",
            totalSinkScanUnavailableHotNets
        );
        appendIntField(
            builder,
            "total_fanout_diagnostics_omitted_by_cap",
            totalFanoutDiagnosticsOmittedByCap
        );
        appendBooleanField(builder, "rapidwright_route_pressure_computed", routePressure.computed);
        appendStringField(
            builder,
            "rapidwright_route_pressure_cache_status",
            routePressure.cacheStatus
        );
        appendStringField(
            builder,
            "rapidwright_route_pressure_cache_lookup_status",
            routePressure.cacheLookupStatus
        );
        appendStringField(builder, "rapidwright_route_pressure_scope", routePressure.scope);
        appendStringField(builder, "rapidwright_route_pressure_status", routePressure.status);
        appendIntField(
            builder,
            "rapidwright_route_pressure_computed_count",
            "computed".equals(routePressure.cacheStatus) ? 1 : 0
        );
        appendIntField(
            builder,
            "rapidwright_route_pressure_cache_hit_count",
            "hit".equals(routePressure.cacheStatus) ? 1 : 0
        );
        appendIntField(
            builder,
            "rapidwright_route_pressure_cache_miss_count",
            "miss".equals(routePressure.cacheLookupStatus) ? 1 : 0
        );
        appendIntField(
            builder,
            "rapidwright_pressure_region_count",
            routePressure.topRegions.size()
        );
        appendIntField(builder, "groups_with_vivado_congestion_overlap", groupsWithVivadoOverlap);
        appendIntField(
            builder,
            "groups_with_rapidwright_pressure_overlap",
            groupsWithRapidWrightPressureOverlap
        );
        builder.append("}");
        return builder.toString();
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

    private static void appendSummary(StringBuilder builder, Summary summary) {
        appendFieldName(builder, "summary");
        builder.append("{");
        appendIntField(builder, "groups_with_unresolved_objects", summary.groupsWithUnresolvedObjects);
        appendIntField(builder, "total_unresolved_pins", summary.totalUnresolvedPins);
        appendIntField(builder, "total_unresolved_cells", summary.totalUnresolvedCells);
        appendIntField(builder, "total_unresolved_nets", summary.totalUnresolvedNets);
        builder.append("}");
    }

    private static void appendGroup(StringBuilder builder, GroupMapping group) {
        builder.append("{");
        appendGroupFields(builder, group);
        builder.append("}");
    }

    private static void appendEnrichmentGroup(
        StringBuilder builder,
        GroupMapping group,
        GeometryResult geometry,
        RouteBranchResult routeBranches,
        FanoutResult fanout,
        OverlapResult overlap
    ) {
        builder.append("{");
        appendStringField(builder, "candidate_group_id", group.input.candidateGroupId);
        appendStringField(
            builder,
            "generated_vivado_path_group_name",
            group.input.generatedGroupName
        );
        appendFieldName(builder, "mapping");
        builder.append("{");
        appendGroupFields(builder, group);
        builder.append("}");
        appendFieldName(builder, "geometry");
        appendGeometry(builder, geometry);
        appendFieldName(builder, "route_branches");
        appendRouteBranches(builder, routeBranches.branches, false);
        appendFieldName(builder, "route_branch_details");
        appendRouteBranches(builder, routeBranches.branches, true);
        appendFieldName(builder, "route_branch_geometry_fallbacks");
        appendRouteBranchGeometryFallbacks(builder, routeBranches.geometryFallbacks);
        appendFieldName(builder, "route_branch_diagnostics");
        appendRouteBranchDiagnostics(builder, routeBranches.diagnostics);
        appendFieldName(builder, "route_branch_summary");
        builder.append("{");
        appendStringField(
            builder,
            "definition",
            "Unique candidate timing branches keyed by net, source pin, and sink pin."
        );
        appendIntField(
            builder,
            "candidate_branch_count",
            routeBranches.branchCandidateCount
        );
        appendIntField(
            builder,
            "candidate_evaluation_limit",
            routeBranches.candidateEvaluationLimit
        );
        appendIntField(
            builder,
            "candidate_evaluation_count",
            routeBranches.candidateEvaluationCount
        );
        appendIntField(
            builder,
            "candidate_omitted_before_evaluation_count",
            routeBranches.candidateOmittedBeforeEvaluationCount
        );
        appendIntField(
            builder,
            "evaluated_unavailable_count",
            routeBranches.evaluatedUnavailableCount
        );
        appendIntField(
            builder,
            "computed_branch_count",
            routeBranches.computedBranchCount
        );
        appendIntField(builder, "emitted_branch_count", routeBranches.branches.size());
        appendIntField(
            builder,
            "computed_branch_omitted_by_emit_cap_count",
            routeBranches.computedBranchOmittedByEmitCapCount
        );
        appendIntField(
            builder,
            "max_net_pips_for_branch_geometry",
            routeBranches.maxNetPipsForBranchGeometry
        );
        appendIntField(builder, "max_branch_walk_pips", routeBranches.maxBranchWalkPips);
        appendIntField(
            builder,
            "full_route_geometry_branch_count",
            routeBranches.fullRouteGeometryBranchCount()
        );
        appendIntField(
            builder,
            "partial_route_geometry_branch_count",
            routeBranches.partialRouteGeometryBranchCount
        );
        appendIntField(
            builder,
            "net_pip_limited_branch_count",
            routeBranches.netPipLimitedBranchCount
        );
        appendIntField(
            builder,
            "branch_walk_limited_branch_count",
            routeBranches.branchWalkLimitedBranchCount
        );
        appendIntField(
            builder,
            "route_geometry_unavailable_branch_count",
            routeBranches.routeGeometryUnavailableBranchCount()
        );
        appendBooleanField(
            builder,
            "route_geometry_limited",
            routeBranches.routeGeometryLimited()
        );
        appendIntField(builder, "diagnostic_count", routeBranches.diagnostics.size());
        appendIntField(builder, "diagnostic_emit_limit", routeBranches.diagnosticEmitLimit);
        appendIntField(
            builder,
            "diagnostics_omitted_by_cap_count",
            routeBranches.diagnosticsOmittedByCapCount
        );
        appendIntField(builder, "max_emitted_branches", routeBranches.maxEmittedBranches);
        appendBooleanField(builder, "evaluation_limited", routeBranches.evaluationLimited());
        appendBooleanField(builder, "source_limited", routeBranches.sourceLimited());
        appendStringField(builder, "status", routeBranches.status());
        appendFieldName(builder, "alternate_routing_richness");
        builder.append("{");
        appendBooleanField(builder, "computed", false);
        appendStringField(
            builder,
            "reason",
            "optional_metric_not_collected_by_current_worker_contract"
        );
        builder.append("}");
        builder.append("}");
        appendFieldName(builder, "fanout");
        appendFanout(builder, fanout);
        appendFieldName(builder, "fanout_details");
        appendFanoutDetails(builder, fanout);
        appendFieldName(builder, "fanout_diagnostics");
        appendFanoutDiagnostics(builder, fanout.diagnostics);
        appendFieldName(builder, "congestion_and_pressure_overlap");
        appendCongestionAndPressureOverlap(builder, overlap);
        appendFieldName(builder, "congestion_and_pressure_overlap_details");
        appendCongestionAndPressureOverlapDetails(builder, overlap);
        appendFieldName(builder, "congestion_and_pressure_overlap_diagnostics");
        appendOverlapDiagnostics(builder, overlap.diagnostics);
        builder.append("}");
    }

    private static void appendGroupFields(StringBuilder builder, GroupMapping group) {
        appendStringField(builder, "candidate_group_id", group.input.candidateGroupId);
        appendStringField(
            builder,
            "generated_vivado_path_group_name",
            group.input.generatedGroupName
        );
        appendStringField(builder, "group_kind", group.input.groupKind);
        appendBooleanField(
            builder,
            "no_through_fallback",
            group.input.noThroughFallback
        );
        appendStringArrayField(builder, "from_set", group.input.fromSet);
        appendStringArrayField(builder, "to_set", group.input.toSet);
        appendStringArrayField(
            builder,
            "covered_seed_path_ids",
            group.input.coveredSeedPathIds
        );
        if (group.input.coveredSeedPathsJson != null
            && !group.input.coveredSeedPathsJson.isEmpty()) {
            appendFieldName(builder, "covered_seed_paths");
            builder.append(group.input.coveredSeedPathsJson);
        }
        if (group.input.matchAnchorJson != null && !group.input.matchAnchorJson.isEmpty()) {
            appendFieldName(builder, "match_anchor");
            builder.append(group.input.matchAnchorJson);
        }
        if (group.input.emitThroughJson != null && !group.input.emitThroughJson.isEmpty()) {
            appendFieldName(builder, "emit_through");
            builder.append(group.input.emitThroughJson);
        }
        appendStringField(
            builder,
            "generated_group_path_tcl",
            group.input.generatedGroupPathTcl
        );
        appendIntField(
            builder,
            "representative_path_count",
            group.input.representativePathCount
        );
        if (group.input.vivadoPathEvidenceLimitsJson != null
            && !group.input.vivadoPathEvidenceLimitsJson.isEmpty()) {
            appendFieldName(builder, "vivado_path_evidence_limits");
            builder.append(group.input.vivadoPathEvidenceLimitsJson);
        }
        if (group.input.mappingPayloadLimitsJson != null
            && !group.input.mappingPayloadLimitsJson.isEmpty()) {
            appendFieldName(builder, "mapping_payload_limits");
            builder.append(group.input.mappingPayloadLimitsJson);
        }
        appendFieldName(builder, "input_object_counts");
        builder.append("{");
        appendIntField(builder, "pins", uniqueOrdered(group.input.orderedPins).size());
        appendIntField(builder, "cells", uniqueOrdered(group.input.orderedCells).size());
        appendIntField(builder, "nets", uniqueOrdered(group.input.orderedNets).size());
        builder.append("}");
        appendFieldName(builder, "resolved");
        builder.append("{");
        appendIntField(builder, "pins", group.resolvedPinNames.size());
        appendIntField(builder, "cells", group.resolvedCellNames.size());
        appendIntField(builder, "nets", group.resolvedNetNames.size());
        appendIntField(builder, "sites", group.siteNames.size());
        appendIntField(builder, "tiles", group.tileNames.size());
        appendIntField(builder, "routed_nets", group.netsWithPips.size());
        appendIntField(builder, "pips", group.routePipKeys.size());
        builder.append("}");
        appendFieldName(builder, "unresolved");
        builder.append("{");
        appendUnresolvedArray(builder, "pins", group.unresolvedPins);
        appendUnresolvedArray(builder, "cells", group.unresolvedCells);
        appendUnresolvedArray(builder, "nets", group.unresolvedNets);
        builder.append("}");
        appendFieldName(builder, "route_object_availability");
        builder.append("{");
        appendIntField(
            builder,
            "nets_with_physical_net",
            group.routeAvailability.netsWithPhysicalNet
        );
        appendIntField(
            builder,
            "nets_missing_physical_net",
            group.routeAvailability.netsMissingPhysicalNet
        );
        appendIntField(builder, "nets_with_pips", group.routeAvailability.netsWithPips);
        appendIntField(builder, "nets_without_pips", group.routeAvailability.netsWithoutPips);
        appendIntField(
            builder,
            "unique_route_tile_count",
            group.routeAvailability.uniqueRouteTileCount
        );
        appendIntField(
            builder,
            "unique_route_pip_count",
            group.routeAvailability.uniqueRoutePipCount
        );
        builder.append("}");
    }

    private static void appendGeometry(StringBuilder builder, GeometryResult geometry) {
        builder.append("{");
        appendStringField(builder, "source", SOURCE);
        appendCoordinateOrUnavailable(
            builder,
            "launch_data_pin_xy",
            geometry.launch,
            geometry.launchUnavailableReason
        );
        appendCoordinateOrUnavailable(
            builder,
            "capture_data_pin_centroid_xy",
            geometry.captureCentroid,
            geometry.captureUnavailableReason
        );
        appendNumberOrUnavailable(
            builder,
            "capture_data_pin_spread_tiles",
            geometry.captureSpreadTiles,
            geometry.captureUnavailableReason
        );
        appendIntField(builder, "capture_endpoint_pin_count", geometry.captureEndpointPinCount);
        appendIntField(
            builder,
            "resolved_capture_endpoint_pin_count",
            geometry.resolvedCaptureEndpointPinCount
        );
        appendIntField(
            builder,
            "unresolved_capture_endpoint_pin_count",
            geometry.unresolvedCaptureEndpointPinCount
        );
        String endpointReason =
            geometry.launchUnavailableReason != null
                ? geometry.launchUnavailableReason
                : geometry.captureUnavailableReason;
        appendNumberOrUnavailable(
            builder,
            "source_to_capture_centroid_distance_tiles",
            geometry.sourceToCaptureDistanceTiles,
            endpointReason
        );
        appendCoordinateOrUnavailable(
            builder,
            "endpoint_midpoint_xy",
            geometry.endpointMidpoint,
            endpointReason
        );
        if (geometry.cellBbox == null) {
            appendUnavailableField(builder, "cell_bbox_tiles", geometry.cellBboxUnavailableReason);
        } else {
            appendFieldName(builder, "cell_bbox_tiles");
            appendBbox(builder, geometry.cellBbox);
        }
        appendCoordinateOrUnavailable(
            builder,
            "interior_logic_centroid_xy",
            geometry.interiorCentroid,
            geometry.interiorUnavailableReason
        );
        appendFieldName(builder, "logic_placement_balance");
        appendLogicBalance(builder, geometry.logicBalance, geometry.balanceUnavailableReason);
        appendIntField(builder, "clock_region_span", geometry.clockRegionSpan);
        appendStringField(builder, "clock_region_span_definition", CLOCK_REGION_SPAN_DEFINITION);
        appendClbHeadroom(builder, geometry.clbHeadroom);
        appendEndpointMix(builder, geometry.endpointMix);
        appendDiagnostics(builder, geometry.diagnostics);
        builder.append("}");
    }

    private static void appendRouteBranches(
        StringBuilder builder,
        List<RouteBranchEvidence> branches,
        boolean includePrivateKeys
    ) {
        builder.append("[");
        for (int index = 0; index < branches.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            RouteBranchEvidence branch = branches.get(index);
            builder.append("{");
            if (includePrivateKeys) {
                appendIntField(builder, "branch_index", branch.branchIndex);
            }
            appendStringField(builder, "source", "RapidWright routed net/PIP traversal");
            appendStringField(builder, "net", branch.netName);
            appendStringField(builder, "source_pin", branch.sourcePinName);
            appendStringField(builder, "sink_pin", branch.sinkPinName);
            appendStringField(builder, "route_geometry_status", branch.routeGeometryStatus);
            appendStringField(builder, "route_geometry_computed", branch.routeGeometryComputed);
            appendIntField(builder, "fanout", branch.fanout);
            appendIntField(builder, "appears_in_path_count", branch.appearsInPathCount);
            appendIntField(builder, "routed_length_tiles", branch.routedLengthTiles);
            appendIntField(builder, "direct_distance_tiles", branch.directDistanceTiles);
            appendDoubleField(builder, "detour_ratio", branch.detourRatio);
            appendIntField(builder, "route_tile_count", branch.routeTileKeys.size());
            appendIntField(builder, "route_pip_count", branch.routePipKeys.size());
            appendIntField(builder, "net_pip_count", branch.netPipCount);
            appendIntField(
                builder,
                "max_net_pips_for_branch_geometry",
                branch.maxNetPipsForBranchGeometry
            );
            appendIntField(builder, "max_branch_walk_pips", branch.maxBranchWalkPips);
            appendBooleanField(builder, "clock_like", branch.clockLike);
            if (includePrivateKeys) {
                appendIntField(
                    builder,
                    "representative_path_rank",
                    branch.representativePathRank
                );
                appendStringField(
                    builder,
                    "source_pin_resolution_mode",
                    branch.sourcePinResolutionMode
                );
                appendStringField(
                    builder,
                    "sink_pin_resolution_mode",
                    branch.sinkPinResolutionMode
                );
                appendStringArrayField(builder, "route_tile_keys", branch.routeTileKeys);
                appendStringArrayField(builder, "route_pip_keys", branch.routePipKeys);
            }
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendRouteBranchGeometryFallbacks(
        StringBuilder builder,
        List<RouteBranchGeometryFallback> fallbacks
    ) {
        builder.append("[");
        for (int index = 0; index < fallbacks.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            RouteBranchGeometryFallback fallback = fallbacks.get(index);
            builder.append("{");
            appendStringField(builder, "source", "RapidWright route geometry endpoint fallback");
            appendStringField(builder, "net", fallback.netName);
            appendStringField(builder, "source_pin", fallback.sourcePinName);
            appendStringField(builder, "sink_pin", fallback.sinkPinName);
            appendStringField(
                builder,
                "route_geometry_status",
                fallback.routeGeometryStatus
            );
            appendStringField(
                builder,
                "route_geometry_computed",
                fallback.routeGeometryComputed
            );
            appendStringField(builder, "reason", fallback.reason);
            appendIntField(builder, "fanout", fallback.fanout);
            appendIntField(builder, "appears_in_path_count", fallback.appearsInPathCount);
            appendIntField(
                builder,
                "representative_path_rank",
                fallback.representativePathRank
            );
            appendIntField(
                builder,
                "representative_net_index",
                fallback.representativeNetIndex
            );
            appendIntField(builder, "direct_distance_tiles", fallback.directDistanceTiles);
            appendStringArrayField(builder, "endpoint_tile_keys", fallback.endpointTileKeys);
            appendBooleanField(builder, "clock_like", fallback.clockLike);
            appendStringField(
                builder,
                "source_pin_resolution_mode",
                fallback.sourcePinResolutionMode
            );
            appendStringField(
                builder,
                "sink_pin_resolution_mode",
                fallback.sinkPinResolutionMode
            );
            appendIntField(builder, "net_pip_count", fallback.netPipCount);
            appendIntField(
                builder,
                "max_net_pips_for_branch_geometry",
                fallback.maxNetPipsForBranchGeometry
            );
            appendIntField(builder, "max_branch_walk_pips", fallback.maxBranchWalkPips);
            appendIntField(builder, "visited_walk_pip_count", fallback.visitedWalkPipCount);
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendRouteBranchDiagnostics(
        StringBuilder builder,
        List<RouteBranchDiagnostic> diagnostics
    ) {
        builder.append("[");
        for (int index = 0; index < diagnostics.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            RouteBranchDiagnostic diagnostic = diagnostics.get(index);
            builder.append("{");
            appendStringField(builder, "candidate_group_id", diagnostic.candidateGroupId);
            appendStringField(builder, "net", diagnostic.netName);
            appendStringField(builder, "source_pin", diagnostic.sourcePinName);
            appendStringField(builder, "sink_pin", diagnostic.sinkPinName);
            appendStringField(builder, "reason", diagnostic.reason);
            appendBooleanField(
                builder,
                "omitted_from_snapshot",
                diagnostic.omittedFromSnapshot
            );
            appendIntField(
                builder,
                "appears_in_path_count",
                diagnostic.appearsInPathCount
            );
            appendIntField(
                builder,
                "representative_path_rank",
                diagnostic.representativePathRank
            );
            appendIntField(
                builder,
                "representative_net_index",
                diagnostic.representativeNetIndex
            );
            if (diagnostic.netPipCount >= 0) {
                appendIntField(builder, "net_pip_count", diagnostic.netPipCount);
            }
            if (diagnostic.maxNetPipsForBranchGeometry >= 0) {
                appendIntField(
                    builder,
                    "max_net_pips_for_branch_geometry",
                    diagnostic.maxNetPipsForBranchGeometry
                );
            }
            if (diagnostic.maxBranchWalkPips >= 0) {
                appendIntField(
                    builder,
                    "max_branch_walk_pips",
                    diagnostic.maxBranchWalkPips
                );
            }
            if (diagnostic.visitedWalkPipCount >= 0) {
                appendIntField(
                    builder,
                    "visited_walk_pip_count",
                    diagnostic.visitedWalkPipCount
                );
            }
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendFanout(StringBuilder builder, FanoutResult fanout) {
        builder.append("{");
        appendStringField(builder, "source", FANOUT_SOURCE);
        appendIntField(builder, "hot_net_count", fanout.hotNetCount);
        appendIntField(builder, "max_fanout", fanout.maxFanout);
        appendDoubleField(builder, "sink_cluster_score_max", fanout.sinkClusterScoreMax);
        appendStringField(
            builder,
            "sink_cluster_score_max_status",
            fanout.sinkClusterScoreMaxStatus()
        );
        appendBooleanField(
            builder,
            "sink_cluster_score_max_metrics_are_exact",
            "exact".equals(fanout.sinkClusterScoreMaxStatus())
        );
        if (!fanout.sinkClusterScoreMaxReason().isEmpty()) {
            appendStringField(
                builder,
                "sink_cluster_score_max_reason",
                fanout.sinkClusterScoreMaxReason()
            );
        }
        appendIntField(builder, "high_fanout_min", fanout.highFanoutMin);
        appendIntField(builder, "hot_net_evaluation_limit", fanout.hotNetEvaluationLimit);
        appendIntField(builder, "max_emitted_hot_nets", fanout.maxEmittedHotNets);
        appendIntField(builder, "max_sink_pins_per_hot_net", fanout.maxHotNetSinkPins);
        appendIntField(builder, "hot_net_candidates_count", fanout.hotNetCandidatesCount);
        appendIntField(builder, "hot_net_evaluation_count", fanout.hotNetEvaluationCount);
        appendIntField(
            builder,
            "hot_net_omitted_before_sink_scan_count",
            fanout.hotNetOmittedBeforeSinkScanCount
        );
        appendIntField(builder, "emitted_hot_net_count", fanout.topHotNets.size());
        appendIntField(
            builder,
            "computed_hot_net_omitted_by_emit_cap_count",
            fanout.computedHotNetOmittedByEmitCapCount
        );
        appendIntField(
            builder,
            "sink_scan_exact_hot_net_count",
            fanout.sinkScanExactHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_sampled_hot_net_count",
            fanout.sinkScanSampledHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_skipped_hot_net_count",
            fanout.sinkScanSkippedHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_unavailable_hot_net_count",
            fanout.sinkScanUnavailableHotNetCount
        );
        appendIntField(builder, "diagnostic_count", fanout.diagnostics.size());
        appendIntField(builder, "diagnostic_emit_limit", fanout.diagnosticEmitLimit);
        appendIntField(
            builder,
            "diagnostics_omitted_by_cap_count",
            fanout.diagnosticsOmittedByCapCount
        );
        appendBooleanField(builder, "evaluation_limited", fanout.evaluationLimited());
        appendBooleanField(builder, "sink_scan_limited", fanout.sinkScanLimited());
        appendBooleanField(builder, "source_limited", fanout.sourceLimited());
        appendStringField(builder, "status", fanout.status());
        appendFieldName(builder, "top_hot_nets");
        appendHotNets(builder, fanout.topHotNets, false);
        builder.append("}");
    }

    private static void appendFanoutDetails(StringBuilder builder, FanoutResult fanout) {
        builder.append("{");
        appendStringField(builder, "source", FANOUT_SOURCE);
        appendIntField(builder, "high_fanout_min", fanout.highFanoutMin);
        appendIntField(builder, "considered_net_count", fanout.consideredNetCount);
        appendIntField(
            builder,
            "considered_non_clock_net_count",
            fanout.consideredNonClockNetCount
        );
        appendIntField(builder, "clock_like_net_count", fanout.clockLikeNetCount);
        appendIntField(builder, "hot_net_count", fanout.hotNetCount);
        appendIntField(builder, "emitted_hot_net_count", fanout.topHotNets.size());
        appendIntField(builder, "max_emitted_hot_nets", fanout.maxEmittedHotNets);
        appendIntField(builder, "hot_net_evaluation_limit", fanout.hotNetEvaluationLimit);
        appendIntField(builder, "max_sink_pins_per_hot_net", fanout.maxHotNetSinkPins);
        appendIntField(builder, "hot_net_candidates_count", fanout.hotNetCandidatesCount);
        appendIntField(builder, "hot_net_evaluation_count", fanout.hotNetEvaluationCount);
        appendIntField(
            builder,
            "hot_net_omitted_before_sink_scan_count",
            fanout.hotNetOmittedBeforeSinkScanCount
        );
        appendIntField(
            builder,
            "computed_hot_net_omitted_by_emit_cap_count",
            fanout.computedHotNetOmittedByEmitCapCount
        );
        appendIntField(
            builder,
            "sink_scan_exact_hot_net_count",
            fanout.sinkScanExactHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_sampled_hot_net_count",
            fanout.sinkScanSampledHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_skipped_hot_net_count",
            fanout.sinkScanSkippedHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_unavailable_hot_net_count",
            fanout.sinkScanUnavailableHotNetCount
        );
        appendBooleanField(builder, "evaluation_limited", fanout.evaluationLimited());
        appendBooleanField(builder, "sink_scan_limited", fanout.sinkScanLimited());
        appendBooleanField(builder, "source_limited", fanout.sourceLimited());
        appendStringField(builder, "status", fanout.status());
        appendIntField(builder, "diagnostic_emit_limit", fanout.diagnosticEmitLimit);
        appendIntField(
            builder,
            "diagnostics_omitted_by_cap_count",
            fanout.diagnosticsOmittedByCapCount
        );
        appendDoubleField(builder, "sink_cluster_score_max", fanout.sinkClusterScoreMax);
        appendStringField(
            builder,
            "sink_cluster_score_max_status",
            fanout.sinkClusterScoreMaxStatus()
        );
        appendFieldName(builder, "top_hot_net_details");
        appendHotNets(builder, fanout.topHotNets, true);
        builder.append("}");
    }

    private static void appendHotNets(
        StringBuilder builder,
        List<HotNetEvidence> hotNets,
        boolean includePrivateDetails
    ) {
        builder.append("[");
        for (int index = 0; index < hotNets.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            HotNetEvidence hotNet = hotNets.get(index);
            builder.append("{");
            appendStringField(builder, "net", hotNet.netName);
            appendIntField(builder, "fanout", hotNet.fanout);
            appendIntField(
                builder,
                "critical_group_coverage",
                hotNet.criticalGroupCoverage
            );
            appendStringField(builder, "load_geometry_status", hotNet.loadGeometryStatus);
            appendIntField(builder, "sink_scan_limit", hotNet.sinkScanLimit);
            appendIntField(
                builder,
                "sink_scan_source_count",
                hotNet.sinkScanSourceCount
            );
            appendIntField(
                builder,
                "sink_scan_inspected_count",
                hotNet.sinkScanInspectedCount
            );
            appendIntField(
                builder,
                "sink_scan_omitted_count",
                hotNet.sinkScanOmittedCount
            );
            appendStringField(builder, "sampling_policy", hotNet.samplingPolicy);
            appendBooleanField(
                builder,
                "sampled_metrics_are_exact",
                hotNet.sampledMetricsAreExact
            );
            appendBooleanField(
                builder,
                "sink_scan_api_materialized_full_list",
                hotNet.sinkScanApiMaterializedFullList
            );
            if (hotNet.loadBboxAreaTiles2 == null) {
                appendUnavailableField(
                    builder,
                    "load_bbox_area_tiles2",
                    hotNet.loadGeometryUnavailableReason
                );
            } else {
                appendIntField(builder, "load_bbox_area_tiles2", hotNet.loadBboxAreaTiles2);
            }
            appendNumberOrUnavailable(
                builder,
                "driver_to_load_centroid_distance_tiles",
                hotNet.driverToLoadCentroidDistanceTiles,
                hotNet.driverDistanceUnavailableReason
            );
            if (includePrivateDetails) {
                appendDoubleField(builder, "sink_cluster_score", hotNet.sinkClusterScore);
                appendIntField(builder, "resolved_load_tile_count", hotNet.resolvedLoadTileCount);
                appendIntField(
                    builder,
                    "unresolved_load_pin_count",
                    hotNet.unresolvedLoadPinCount
                );
                appendBooleanField(
                    builder,
                    "net_has_resolved_route_branch",
                    hotNet.fromResolvedRouteBranch
                );
                appendStringField(builder, "driver_source_pin", hotNet.driverSourcePinName);
                appendStringField(builder, "driver_tile_key", hotNet.driverTileKey);
                if (hotNet.loadBbox != null && hotNet.loadBbox.hasAny()) {
                    appendFieldName(builder, "load_bbox_tiles");
                    appendBbox(builder, hotNet.loadBbox);
                } else {
                    appendUnavailableField(
                        builder,
                        "load_bbox_tiles",
                        hotNet.loadGeometryUnavailableReason
                    );
                }
                appendCoordinateOrUnavailable(
                    builder,
                    "load_centroid_xy",
                    hotNet.loadCentroid,
                    hotNet.loadGeometryUnavailableReason
                );
            }
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendFanoutDiagnostics(
        StringBuilder builder,
        List<FanoutDiagnostic> diagnostics
    ) {
        builder.append("[");
        for (int index = 0; index < diagnostics.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            FanoutDiagnostic diagnostic = diagnostics.get(index);
            builder.append("{");
            appendStringField(builder, "candidate_group_id", diagnostic.candidateGroupId);
            appendStringField(builder, "net", diagnostic.netName);
            appendStringField(builder, "reason", diagnostic.reason);
            appendBooleanField(
                builder,
                "omitted_from_snapshot",
                diagnostic.omittedFromSnapshot
            );
            if (diagnostic.fanout >= 0) {
                appendIntField(builder, "fanout", diagnostic.fanout);
            }
            if (diagnostic.criticalGroupCoverage >= 0) {
                appendIntField(
                    builder,
                    "critical_group_coverage",
                    diagnostic.criticalGroupCoverage
                );
            }
            if (diagnostic.representativePathRank >= 0) {
                appendIntField(
                    builder,
                    "representative_path_rank",
                    diagnostic.representativePathRank
                );
            }
            if (diagnostic.representativeNetIndex >= 0) {
                appendIntField(
                    builder,
                    "representative_net_index",
                    diagnostic.representativeNetIndex
                );
            }
            if (diagnostic.sinkScanLimit >= 0) {
                appendIntField(builder, "sink_scan_limit", diagnostic.sinkScanLimit);
            }
            if (diagnostic.sinkScanSourceCount >= 0) {
                appendIntField(
                    builder,
                    "sink_scan_source_count",
                    diagnostic.sinkScanSourceCount
                );
            }
            if (diagnostic.sinkScanInspectedCount >= 0) {
                appendIntField(
                    builder,
                    "sink_scan_inspected_count",
                    diagnostic.sinkScanInspectedCount
                );
            }
            if (diagnostic.sinkScanOmittedCount >= 0) {
                appendIntField(
                    builder,
                    "sink_scan_omitted_count",
                    diagnostic.sinkScanOmittedCount
                );
            }
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendVivadoCongestionSummary(
        StringBuilder builder,
        VivadoCongestionSummary summary
    ) {
        builder.append("{");
        appendStringField(builder, "source", VIVADO_CONGESTION_SOURCE);
        appendBooleanField(builder, "collected", summary.collected);
        if (!summary.collected) {
            appendStringField(builder, "reason", summary.reason);
            builder.append("}");
            return;
        }
        if (summary.stage != null && !summary.stage.isBlank()) {
            appendStringField(builder, "stage", summary.stage);
        }
        appendStringField(builder, "definition", VIVADO_CONGESTION_DEFINITION);
        appendIntField(builder, "num_reported_congestion_areas", summary.areas.size());
        int maxLevel = 0;
        for (VivadoCongestionArea area : summary.areas) {
            maxLevel = Math.max(maxLevel, area.level);
        }
        appendIntField(builder, "max_congestion_level", maxLevel);
        appendFieldName(builder, "areas");
        builder.append("[");
        for (int index = 0; index < summary.areas.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            VivadoCongestionArea area = summary.areas.get(index);
            builder.append("{");
            appendStringField(builder, "area_id", area.areaId);
            appendIntField(builder, "level", area.level);
            appendStringField(builder, "direction", area.direction);
            appendFieldName(builder, "bbox_tiles");
            appendBboxCoordinates(builder, area.bbox);
            if (area.routingUtilizationPercent != null) {
                appendDoubleField(
                    builder,
                    "routing_utilization_percent",
                    area.routingUtilizationPercent
                );
            }
            builder.append("}");
        }
        builder.append("]");
        builder.append("}");
    }

    private static void appendRoutePressureSummary(
        StringBuilder builder,
        RoutePressureSummary summary
    ) {
        builder.append("{");
        appendStringField(builder, "source", ROUTE_PRESSURE_SOURCE);
        appendBooleanField(builder, "computed", summary.computed);
        appendStringField(builder, "definition", ROUTE_PRESSURE_DEFINITION);
        appendStringField(builder, "scope", summary.scope);
        appendStringField(builder, "route_pressure_mode", summary.mode);
        appendStringField(builder, "status", summary.status);
        appendStringField(builder, "cache_status", summary.cacheStatus);
        appendStringField(builder, "cache_lookup_status", summary.cacheLookupStatus);
        appendBooleanField(builder, "cache_reused", summary.cacheReused);
        appendFieldName(builder, "cache_key");
        appendRoutePressureCacheKey(builder, summary.cacheKey);
        appendIntField(builder, "total_nets_visited", summary.totalNetsVisited);
        appendIntField(builder, "routed_nets_with_pips", summary.routedNetsWithPips);
        appendIntField(builder, "routed_pips_considered", summary.routedPipsConsidered);
        appendIntField(builder, "skipped_pips_without_tile", summary.skippedPipsWithoutTile);
        appendIntField(builder, "candidate_window_count", summary.candidateWindowCount);
        appendIntField(builder, "max_route_pressure_regions", summary.maxRegions);
        appendFieldName(builder, "window_size_tiles");
        builder.append("[")
            .append(summary.windowWidth)
            .append(",")
            .append(summary.windowHeight)
            .append("]");
        if (!summary.computed) {
            appendStringField(
                builder,
                "reason",
                summary.reason == null ? "not_computed" : summary.reason
            );
            builder.append("}");
            return;
        }
        appendFieldName(builder, "top_pressure_regions");
        builder.append("[");
        for (int index = 0; index < summary.topRegions.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            PressureRegion region = summary.topRegions.get(index);
            builder.append("{");
            appendStringField(builder, "region_id", region.regionId);
            appendFieldName(builder, "bbox_tiles");
            appendBboxCoordinates(builder, region.bbox);
            appendIntField(builder, "used_pips_in_window", region.usedPipsInWindow);
            appendIntField(
                builder,
                "unique_nets_crossing_window",
                region.uniqueNetsCrossingWindow
            );
            builder.append("}");
        }
        builder.append("]");
        builder.append("}");
    }

    private static void appendRoutePressureCacheKey(
        StringBuilder builder,
        RoutePressureCacheKey key
    ) {
        builder.append("{");
        appendStringField(builder, "checkpoint_path", key.checkpointPath);
        appendLongField(builder, "checkpoint_byte_count", key.byteCount);
        appendStringField(
            builder,
            "checkpoint_sha256_prefix",
            sha256Prefix(key.sha256)
        );
        appendFieldName(builder, "window_size_tiles");
        builder.append("[")
            .append(key.windowWidth)
            .append(",")
            .append(key.windowHeight)
            .append("]");
        appendIntField(builder, "max_route_pressure_regions", key.maxRegions);
        appendStringField(builder, "route_pressure_mode", key.mode);
        builder.append("}");
    }

    private static void appendRoutePressureDiagnostics(
        StringBuilder builder,
        RoutePressureSummary summary
    ) {
        builder.append("{");
        appendStringField(builder, "source", ROUTE_PRESSURE_SOURCE);
        appendStringField(builder, "definition", ROUTE_PRESSURE_DEFINITION);
        appendStringField(builder, "scope", summary.scope);
        appendStringField(builder, "route_pressure_mode", summary.mode);
        appendStringField(builder, "status", summary.status);
        appendStringField(builder, "cache_status", summary.cacheStatus);
        appendStringField(builder, "cache_lookup_status", summary.cacheLookupStatus);
        appendBooleanField(builder, "cache_reused", summary.cacheReused);
        appendFieldName(builder, "cache_key");
        appendRoutePressureCacheKey(builder, summary.cacheKey);
        appendStringField(
            builder,
            "net_policy",
            "all routed nets with PIPs from loaded DCP; clock and static nets included"
        );
        appendFieldName(builder, "window_size_tiles");
        builder.append("[")
            .append(summary.windowWidth)
            .append(",")
            .append(summary.windowHeight)
            .append("]");
        appendIntField(builder, "total_nets_visited", summary.totalNetsVisited);
        appendIntField(builder, "routed_nets_with_pips", summary.routedNetsWithPips);
        appendIntField(builder, "routed_pips_considered", summary.routedPipsConsidered);
        appendIntField(builder, "skipped_pips_without_tile", summary.skippedPipsWithoutTile);
        appendIntField(builder, "candidate_window_count", summary.candidateWindowCount);
        appendIntField(builder, "emitted_region_count", summary.topRegions.size());
        if (!summary.computed) {
            appendStringField(
                builder,
                "reason",
                summary.reason == null ? "not_computed" : summary.reason
            );
        }
        builder.append("}");
    }

    private static void appendCongestionAndPressureOverlap(
        StringBuilder builder,
        OverlapResult overlap
    ) {
        builder.append("{");
        appendFieldName(builder, "vivado");
        builder.append("{");
        appendStringField(builder, "source", VIVADO_OVERLAP_SOURCE);
        appendBooleanField(builder, "collected", overlap.vivadoCollected);
        if (!overlap.vivadoCollected) {
            appendStringField(
                builder,
                "reason",
                overlap.vivadoReason == null ? "not_collected" : overlap.vivadoReason
            );
        }
        appendFieldName(builder, "areas");
        builder.append("[");
        for (int index = 0; index < overlap.vivadoAreas.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            VivadoOverlapArea area = overlap.vivadoAreas.get(index);
            builder.append("{");
            appendStringField(builder, "area_id", area.areaId);
            appendIntField(builder, "level", area.level);
            appendStringField(builder, "direction", area.direction);
            appendDoubleField(
                builder,
                "fraction_route_pips_inside",
                area.fractionRoutePipsInside
            );
            appendIntField(builder, "num_path_cells_inside", area.numPathCellsInside);
            appendIntField(
                builder,
                "num_path_route_pips_inside",
                area.numPathRoutePipsInside
            );
            builder.append("}");
        }
        builder.append("]");
        builder.append("}");
        appendFieldName(builder, "rapidwright_pressure");
        builder.append("{");
        appendStringField(builder, "source", ROUTE_PRESSURE_OVERLAP_SOURCE);
        appendBooleanField(builder, "computed", overlap.routePressureComputed);
        appendStringField(builder, "scope", overlap.routePressureScope);
        appendStringField(builder, "route_pressure_mode", overlap.routePressureMode);
        appendStringField(
            builder,
            "route_pressure_cache_status",
            overlap.routePressureCacheStatus
        );
        appendStringField(
            builder,
            "route_pressure_cache_lookup_status",
            overlap.routePressureCacheLookupStatus
        );
        appendBooleanField(
            builder,
            "route_pressure_cache_reused",
            overlap.routePressureCacheReused
        );
        if (!overlap.routePressureComputed) {
            appendStringField(
                builder,
                "reason",
                overlap.routePressureReason == null ? "not_computed" : overlap.routePressureReason
            );
        }
        appendFieldName(builder, "regions");
        builder.append("[");
        for (int index = 0; index < overlap.pressureRegions.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            PressureOverlapRegion region = overlap.pressureRegions.get(index);
            builder.append("{");
            appendStringField(builder, "region_id", region.regionId);
            appendIntField(
                builder,
                "path_group_pips_inside_region",
                region.pathGroupPipsInsideRegion
            );
            appendDoubleField(
                builder,
                "fraction_worst_path_pips_inside",
                region.fractionWorstPathPipsInside
            );
            builder.append("}");
        }
        builder.append("]");
        builder.append("}");
        builder.append("}");
    }

    private static void appendCongestionAndPressureOverlapDetails(
        StringBuilder builder,
        OverlapResult overlap
    ) {
        builder.append("{");
        appendStringField(
            builder,
            "route_pip_source",
            "emitted Prompt 9 route-branch PIPs for the candidate group"
        );
        appendStringField(
            builder,
            "worst_path_route_pip_set_source",
            overlap.worstPathRoutePipSetSource
        );
        appendIntField(
            builder,
            "total_group_route_pips_considered",
            overlap.totalGroupRoutePipsConsidered
        );
        appendIntField(
            builder,
            "total_worst_path_route_pips_considered",
            overlap.totalWorstPathRoutePipsConsidered
        );
        appendIntField(
            builder,
            "resolved_cell_coordinate_count",
            overlap.resolvedCellCoordinateCount
        );
        appendIntField(
            builder,
            "max_overlap_regions_per_group",
            overlap.maxOverlapRegionsPerGroup
        );
        builder.append("}");
    }

    private static void appendOverlapDiagnostics(
        StringBuilder builder,
        List<OverlapDiagnostic> diagnostics
    ) {
        builder.append("[");
        for (int index = 0; index < diagnostics.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            OverlapDiagnostic diagnostic = diagnostics.get(index);
            builder.append("{");
            appendStringField(builder, "candidate_group_id", diagnostic.candidateGroupId);
            appendStringField(builder, "field", diagnostic.field);
            appendStringField(builder, "reason", diagnostic.reason);
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendCoordinateOrUnavailable(
        StringBuilder builder,
        String fieldName,
        Coordinate coordinate,
        String reason
    ) {
        if (coordinate == null) {
            appendUnavailableField(builder, fieldName, reason);
            return;
        }
        appendFieldName(builder, fieldName);
        builder.append("[")
            .append(numberJson(coordinate.x))
            .append(",")
            .append(numberJson(coordinate.y))
            .append("]");
    }

    private static void appendNumberOrUnavailable(
        StringBuilder builder,
        String fieldName,
        Double value,
        String reason
    ) {
        if (value == null) {
            appendUnavailableField(builder, fieldName, reason);
            return;
        }
        appendDoubleField(builder, fieldName, value);
    }

    private static void appendLogicBalance(
        StringBuilder builder,
        LogicBalance balance,
        String unavailableReason
    ) {
        builder.append("{");
        appendStringField(builder, "definition", BALANCE_DEFINITION);
        if (balance == null) {
            appendBooleanField(builder, "available", false);
            appendStringField(
                builder,
                "reason",
                unavailableReason == null ? "logic_balance_unavailable" : unavailableReason
            );
        } else {
            appendBooleanField(builder, "available", true);
            appendDoubleField(
                builder,
                "along_launch_to_capture_fraction",
                balance.alongLaunchToCaptureFraction
            );
            appendDoubleField(
                builder,
                "perpendicular_offset_tiles",
                balance.perpendicularOffsetTiles
            );
            appendDoubleField(
                builder,
                "source_side_cell_fraction",
                balance.sourceSideCellFraction
            );
            appendDoubleField(
                builder,
                "sink_side_cell_fraction",
                balance.sinkSideCellFraction
            );
        }
        builder.append("}");
    }

    private static void appendClbHeadroom(StringBuilder builder, ClbHeadroom headroom) {
        if (headroom == null || headroom.value == null) {
            appendUnavailableField(
                builder,
                "clb_site_headroom_in_expanded_bbox",
                headroom == null ? "clb_headroom_unavailable" : headroom.unavailableReason
            );
            return;
        }
        appendDoubleField(builder, "clb_site_headroom_in_expanded_bbox", headroom.value);
        appendFieldName(builder, "clb_site_headroom_details");
        builder.append("{");
        appendStringField(
            builder,
            "definition",
            "CLB-like sites in cell bbox expanded by "
                + headroom.expansionTiles
                + " tile columns/rows; value=(available-occupied)/available."
        );
        appendIntField(builder, "expansion_tiles", headroom.expansionTiles);
        appendIntField(builder, "available_clb_like_sites", headroom.availableClbLikeSites);
        appendIntField(builder, "occupied_clb_like_sites", headroom.occupiedClbLikeSites);
        appendFieldName(builder, "expanded_bbox_tiles");
        appendBbox(builder, headroom.expandedBbox);
        builder.append("}");
    }

    private static void appendEndpointMix(StringBuilder builder, EndpointMix mix) {
        appendFieldName(builder, "hard_block_endpoint_mix");
        builder.append("{");
        if (mix.classifiedEndpointCount <= 0) {
            appendDoubleField(builder, "clb", 0.0);
            appendDoubleField(builder, "bram", 0.0);
            appendDoubleField(builder, "dsp", 0.0);
            appendDoubleField(builder, "uram", 0.0);
            appendIntField(builder, "classified_endpoint_count", 0);
            appendIntField(builder, "unclassified_endpoint_count", mix.unclassifiedEndpointCount);
            appendBooleanField(builder, "available", false);
            appendStringField(builder, "reason", mix.unavailableReason);
            builder.append("}");
            return;
        }
        double count = mix.classifiedEndpointCount;
        appendDoubleField(builder, "clb", mix.clbCount / count);
        appendDoubleField(builder, "bram", mix.bramCount / count);
        appendDoubleField(builder, "dsp", mix.dspCount / count);
        appendDoubleField(builder, "uram", mix.uramCount / count);
        appendIntField(builder, "classified_endpoint_count", mix.classifiedEndpointCount);
        appendIntField(builder, "unclassified_endpoint_count", mix.unclassifiedEndpointCount);
        appendBooleanField(builder, "available", true);
        builder.append("}");
    }

    private static void appendDiagnostics(StringBuilder builder, List<Diagnostic> diagnostics) {
        appendFieldName(builder, "diagnostics");
        builder.append("[");
        for (int index = 0; index < diagnostics.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            Diagnostic diagnostic = diagnostics.get(index);
            builder.append("{");
            appendStringField(builder, "field", diagnostic.field);
            appendStringField(builder, "reason", diagnostic.reason);
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendBbox(StringBuilder builder, BBox bbox) {
        builder.append("{");
        appendIntField(builder, "xmin", bbox.xmin);
        appendIntField(builder, "xmax", bbox.xmax);
        appendIntField(builder, "ymin", bbox.ymin);
        appendIntField(builder, "ymax", bbox.ymax);
        appendIntField(builder, "area_tiles2", bbox.areaTiles2());
        builder.append("}");
    }

    private static void appendBboxCoordinates(StringBuilder builder, BBox bbox) {
        builder.append("{");
        appendIntField(builder, "xmin", bbox.xmin);
        appendIntField(builder, "xmax", bbox.xmax);
        appendIntField(builder, "ymin", bbox.ymin);
        appendIntField(builder, "ymax", bbox.ymax);
        builder.append("}");
    }

    private static void appendUnavailableField(StringBuilder builder, String fieldName, String reason) {
        appendFieldName(builder, fieldName);
        builder.append("{");
        appendBooleanField(builder, "available", false);
        appendStringField(builder, "reason", reason == null ? "unavailable" : reason);
        builder.append("}");
    }

    private static void appendUnresolvedArray(
        StringBuilder builder,
        String fieldName,
        List<Unresolved> unresolved
    ) {
        appendFieldName(builder, fieldName);
        builder.append("[");
        for (int index = 0; index < unresolved.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            Unresolved item = unresolved.get(index);
            builder.append("{");
            appendStringField(builder, "name", item.name);
            appendStringField(builder, "reason", item.reason);
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendStringArrayField(
        StringBuilder builder,
        String fieldName,
        List<String> values
    ) {
        appendFieldName(builder, fieldName);
        builder.append("[");
        for (int index = 0; index < values.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            builder.append("\"").append(JsonSupport.escape(values.get(index))).append("\"");
        }
        builder.append("]");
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

    private static void appendBooleanField(StringBuilder builder, String name, boolean value) {
        appendFieldName(builder, name);
        builder.append(value ? "true" : "false");
    }

    private static void appendIntField(StringBuilder builder, String name, int value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static void appendLongField(StringBuilder builder, String name, long value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static void appendDoubleField(StringBuilder builder, String name, double value) {
        appendFieldName(builder, name);
        builder.append(numberJson(value));
    }

    private static String numberJson(double value) {
        if (!Double.isFinite(value)) {
            throw new IllegalArgumentException("RapidWright enrichment produced non-finite geometry");
        }
        double rounded = Math.rint(value * 1_000_000.0) / 1_000_000.0;
        if (Math.abs(rounded) == 0.0) {
            rounded = 0.0;
        }
        if (Math.rint(rounded) == rounded) {
            return Long.toString((long) rounded);
        }
        String text = String.format(Locale.ROOT, "%.6f", rounded);
        while (text.contains(".") && text.endsWith("0")) {
            text = text.substring(0, text.length() - 1);
        }
        if (text.endsWith(".")) {
            text = text.substring(0, text.length() - 1);
        }
        return text;
    }

    private static String sha256Prefix(String sha256) {
        if (sha256 == null || sha256.length() <= 16) {
            return sha256 == null ? "" : sha256;
        }
        return sha256.substring(0, 16);
    }

    private static final class GroupInput {
        private final String candidateGroupId;
        private final String generatedGroupName;
        private final String groupKind;
        private final boolean noThroughFallback;
        private final List<String> fromSet;
        private final List<String> toSet;
        private final List<String> coveredSeedPathIds;
        private final String coveredSeedPathsJson;
        private final String matchAnchorJson;
        private final String emitThroughJson;
        private final String generatedGroupPathTcl;
        private final String firstDataSourcePin;
        private final List<String> timingEndpointPins;
        private final List<String> captureDataPins;
        private final List<String> orderedPins;
        private final List<String> orderedCells;
        private final List<String> orderedNets;
        private final List<RouteBranchObservation> routeBranchObservations;
        private final int representativePathCount;
        private final String vivadoPathEvidenceLimitsJson;
        private final String mappingPayloadLimitsJson;

        private GroupInput(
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

    private static final class GroupMapping {
        private final GroupInput input;
        private final Set<String> resolvedPinNames = new LinkedHashSet<>();
        private final Set<String> resolvedCellNames = new LinkedHashSet<>();
        private final Set<String> resolvedNetNames = new LinkedHashSet<>();
        private final Set<String> siteNames = new LinkedHashSet<>();
        private final Set<String> tileNames = new LinkedHashSet<>();
        private final Set<String> netsWithPips = new LinkedHashSet<>();
        private final Set<String> routeTileNames = new LinkedHashSet<>();
        private final Set<String> routePipKeys = new LinkedHashSet<>();
        private final Map<String, Cell> resolvedCellsByName = new LinkedHashMap<>();
        private final Map<String, Net> resolvedNetsByName = new LinkedHashMap<>();
        private final Map<String, SitePinInst> resolvedPinsByName = new LinkedHashMap<>();
        private final List<Unresolved> unresolvedPins = new ArrayList<>();
        private final List<Unresolved> unresolvedCells = new ArrayList<>();
        private final List<Unresolved> unresolvedNets = new ArrayList<>();
        private final RouteAvailability routeAvailability = new RouteAvailability();

        private GroupMapping(GroupInput input) {
            this.input = input;
        }
    }

    private static final class GeometryResult {
        private Coordinate launch;
        private String launchUnavailableReason;
        private Coordinate captureCentroid;
        private String captureUnavailableReason;
        private Double captureSpreadTiles;
        private int captureEndpointPinCount;
        private int resolvedCaptureEndpointPinCount;
        private int unresolvedCaptureEndpointPinCount;
        private Double sourceToCaptureDistanceTiles;
        private Coordinate endpointMidpoint;
        private BBox cellBbox;
        private String cellBboxUnavailableReason;
        private Coordinate interiorCentroid;
        private String interiorUnavailableReason;
        private LogicBalance logicBalance;
        private String balanceUnavailableReason;
        private int clockRegionSpan;
        private ClbHeadroom clbHeadroom;
        private EndpointMix endpointMix;
        private final List<Diagnostic> diagnostics = new ArrayList<>();
    }

    private static final class Coordinate {
        private final double x;
        private final double y;

        private Coordinate(double x, double y) {
            this.x = x;
            this.y = y;
        }

        private static Coordinate centroid(List<Coordinate> coordinates) {
            double sumX = 0.0;
            double sumY = 0.0;
            for (Coordinate coordinate : coordinates) {
                sumX += coordinate.x;
                sumY += coordinate.y;
            }
            return new Coordinate(sumX / coordinates.size(), sumY / coordinates.size());
        }

        private static Coordinate midpoint(Coordinate left, Coordinate right) {
            return new Coordinate((left.x + right.x) / 2.0, (left.y + right.y) / 2.0);
        }
    }

    private static final class CellCoordinate {
        private final String cellName;
        private final Coordinate coordinate;

        private CellCoordinate(String cellName, Coordinate coordinate) {
            this.cellName = cellName;
            this.coordinate = coordinate;
        }
    }

    private static final class BBox {
        private int xmin = Integer.MAX_VALUE;
        private int xmax = Integer.MIN_VALUE;
        private int ymin = Integer.MAX_VALUE;
        private int ymax = Integer.MIN_VALUE;

        private void include(Tile tile) {
            include(tile.getColumn(), tile.getRow());
        }

        private void include(int x, int y) {
            xmin = Math.min(xmin, x);
            xmax = Math.max(xmax, x);
            ymin = Math.min(ymin, y);
            ymax = Math.max(ymax, y);
        }

        private boolean hasAny() {
            return xmin <= xmax && ymin <= ymax;
        }

        private boolean contains(Tile tile) {
            if (!hasAny()) {
                return false;
            }
            int x = tile.getColumn();
            int y = tile.getRow();
            return x >= xmin && x <= xmax && y >= ymin && y <= ymax;
        }

        private boolean contains(Coordinate coordinate) {
            if (!hasAny()) {
                return false;
            }
            return coordinate.x >= xmin
                && coordinate.x <= xmax
                && coordinate.y >= ymin
                && coordinate.y <= ymax;
        }

        private BBox expanded(int margin) {
            BBox expanded = new BBox();
            expanded.include(xmin - margin, ymin - margin);
            expanded.include(xmax + margin, ymax + margin);
            return expanded;
        }

        private int areaTiles2() {
            if (!hasAny()) {
                return 0;
            }
            return (xmax - xmin + 1) * (ymax - ymin + 1);
        }

        private BBox copy() {
            BBox copy = new BBox();
            copy.xmin = xmin;
            copy.xmax = xmax;
            copy.ymin = ymin;
            copy.ymax = ymax;
            return copy;
        }
    }

    private static final class LogicBalance {
        private double alongLaunchToCaptureFraction;
        private double perpendicularOffsetTiles;
        private double sourceSideCellFraction;
        private double sinkSideCellFraction;
    }

    private static final class ClbHeadroom {
        private Double value;
        private String unavailableReason;
        private BBox expandedBbox;
        private int expansionTiles;
        private int availableClbLikeSites;
        private int occupiedClbLikeSites;
    }

    private static final class EndpointMix {
        private int clbCount;
        private int bramCount;
        private int dspCount;
        private int uramCount;
        private int classifiedEndpointCount;
        private int unclassifiedEndpointCount;
        private String unavailableReason = "no_classified_endpoint_cells";
    }

    private static final class FanoutAccumulator {
        private final String netName;
        private final Set<Integer> pathRanks = new LinkedHashSet<>();
        private int representativePathRank = Integer.MAX_VALUE;
        private int representativeNetIndex = Integer.MAX_VALUE;
        private int sourceNetIndex = Integer.MAX_VALUE;
        private String sourcePinName;
        private boolean fromResolvedRouteBranch;

        private FanoutAccumulator(String netName) {
            this.netName = netName;
        }

        private int coverage() {
            if (!pathRanks.isEmpty()) {
                return pathRanks.size();
            }
            return 1;
        }

        private int representativePathRankForSort() {
            return representativePathRank == Integer.MAX_VALUE ? Integer.MAX_VALUE : representativePathRank;
        }

        private int representativeNetIndexForSort() {
            return representativeNetIndex == Integer.MAX_VALUE ? Integer.MAX_VALUE : representativeNetIndex;
        }

        private int representativePathRankForDiagnostic() {
            return representativePathRank == Integer.MAX_VALUE ? -1 : representativePathRank;
        }

        private int representativeNetIndexForDiagnostic() {
            return representativeNetIndex == Integer.MAX_VALUE ? -1 : representativeNetIndex;
        }
    }

    private static final class HotNetCandidate {
        private static final Comparator<HotNetCandidate> ORDER =
            Comparator.comparingInt((HotNetCandidate candidate) -> candidate.accumulator.coverage())
                .reversed()
                .thenComparing(Comparator.comparingInt((HotNetCandidate candidate) -> candidate.fanout).reversed())
                .thenComparing(candidate -> candidate.accumulator.representativePathRankForSort())
                .thenComparing(candidate -> candidate.accumulator.representativeNetIndexForSort())
                .thenComparing(candidate -> candidate.accumulator.netName);

        private final FanoutAccumulator accumulator;
        private final Net net;
        private final int fanout;

        private HotNetCandidate(FanoutAccumulator accumulator, Net net, int fanout) {
            this.accumulator = accumulator;
            this.net = net;
            this.fanout = fanout;
        }
    }

    private static final class FanoutResult {
        private final int highFanoutMin;
        private final int hotNetEvaluationLimit;
        private final int maxEmittedHotNets;
        private final int maxHotNetSinkPins;
        private final int diagnosticEmitLimit;
        private int consideredNetCount;
        private int consideredNonClockNetCount;
        private int clockLikeNetCount;
        private int hotNetCount;
        private int hotNetCandidatesCount;
        private int hotNetEvaluationCount;
        private int hotNetOmittedBeforeSinkScanCount;
        private int computedHotNetOmittedByEmitCapCount;
        private int sinkScanExactHotNetCount;
        private int sinkScanSampledHotNetCount;
        private int sinkScanSkippedHotNetCount;
        private int sinkScanUnavailableHotNetCount;
        private int diagnosticsOmittedByCapCount;
        private int maxFanout;
        private double sinkClusterScoreMax;
        private final List<HotNetEvidence> topHotNets = new ArrayList<>();
        private final List<FanoutDiagnostic> diagnostics = new ArrayList<>();

        private FanoutResult(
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

        private void recordHotNetEvidence(HotNetEvidence evidence) {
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

        private void addDiagnostic(FanoutDiagnostic diagnostic) {
            if (diagnostics.size() < diagnosticEmitLimit) {
                diagnostics.add(diagnostic);
            } else {
                diagnosticsOmittedByCapCount++;
            }
        }

        private boolean evaluationLimited() {
            return hotNetOmittedBeforeSinkScanCount > 0;
        }

        private boolean sinkScanLimited() {
            return sinkScanSampledHotNetCount > 0 || sinkScanSkippedHotNetCount > 0;
        }

        private boolean sourceLimited() {
            return evaluationLimited()
                || sinkScanLimited()
                || computedHotNetOmittedByEmitCapCount > 0
                || diagnosticsOmittedByCapCount > 0;
        }

        private String status() {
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

        private String sinkClusterScoreMaxStatus() {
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

        private String sinkClusterScoreMaxReason() {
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

    private static final class HotNetEvidence {
        private final String netName;
        private final int fanout;
        private final int criticalGroupCoverage;
        private final BBox loadBbox;
        private final Integer loadBboxAreaTiles2;
        private final Coordinate loadCentroid;
        private final String loadGeometryUnavailableReason;
        private final String driverTileKey;
        private final Double driverToLoadCentroidDistanceTiles;
        private final String driverDistanceUnavailableReason;
        private final double sinkClusterScore;
        private final int resolvedLoadTileCount;
        private final int unresolvedLoadPinCount;
        private final boolean fromResolvedRouteBranch;
        private final String driverSourcePinName;
        private final String loadGeometryStatus;
        private final int sinkScanLimit;
        private final int sinkScanSourceCount;
        private final int sinkScanInspectedCount;
        private final int sinkScanOmittedCount;
        private final String samplingPolicy;
        private final boolean sampledMetricsAreExact;
        private final boolean sinkScanApiMaterializedFullList;

        private HotNetEvidence(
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

        private int loadBboxAreaForSort() {
            return loadBboxAreaTiles2 == null ? -1 : loadBboxAreaTiles2;
        }
    }

    private static final class SinkPoint {
        private static final Comparator<SinkPoint> ORDER =
            Comparator.comparingInt((SinkPoint point) -> point.x)
                .thenComparingInt(point -> point.y);

        private final int x;
        private final int y;

        private SinkPoint(int x, int y) {
            this.x = x;
            this.y = y;
        }

        private int distanceTo(SinkPoint other) {
            return Math.abs(x - other.x) + Math.abs(y - other.y);
        }
    }

    private static final class FanoutDiagnostic {
        private final String candidateGroupId;
        private final String netName;
        private final String reason;
        private final boolean omittedFromSnapshot;
        private final int fanout;
        private final int criticalGroupCoverage;
        private final int representativePathRank;
        private final int representativeNetIndex;
        private final int sinkScanLimit;
        private final int sinkScanSourceCount;
        private final int sinkScanInspectedCount;
        private final int sinkScanOmittedCount;

        private FanoutDiagnostic(String candidateGroupId, String netName, String reason) {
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

        private FanoutDiagnostic(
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

    private static final class VivadoCongestionSummary {
        private final boolean collected;
        private final String reason;
        private final String stage;
        private final List<VivadoCongestionArea> areas;

        private VivadoCongestionSummary(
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

        private static VivadoCongestionSummary notCollected(String reason) {
            return new VivadoCongestionSummary(
                false,
                reason == null || reason.isBlank() ? "not_collected" : reason,
                "",
                Collections.emptyList()
            );
        }
    }

    private static final class VivadoCongestionArea {
        private final String areaId;
        private final int level;
        private final String direction;
        private final BBox bbox;
        private final Double routingUtilizationPercent;

        private VivadoCongestionArea(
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

    private static final class RoutePressureSummary {
        private boolean computed;
        private String reason;
        private String scope = ROUTE_PRESSURE_SCOPE;
        private String mode = ROUTE_PRESSURE_MODE;
        private String status = "unavailable";
        private String cacheStatus = "computed";
        private String cacheLookupStatus = "miss";
        private boolean cacheReused;
        private RoutePressureCacheKey cacheKey = RoutePressureCacheKey.unset();
        private int totalNetsVisited;
        private int routedNetsWithPips;
        private int routedPipsConsidered;
        private int skippedPipsWithoutTile;
        private int candidateWindowCount;
        private int windowWidth = DEFAULT_ROUTE_PRESSURE_WINDOW_WIDTH;
        private int windowHeight = DEFAULT_ROUTE_PRESSURE_WINDOW_HEIGHT;
        private int maxRegions = DEFAULT_MAX_ROUTE_PRESSURE_REGIONS;
        private final List<PressureRegion> topRegions = new ArrayList<>();

        private RoutePressureSummary copyForCacheStorage() {
            RoutePressureSummary copy = copy();
            copy.cacheStatus = "computed";
            copy.cacheLookupStatus = "miss";
            copy.cacheReused = false;
            copy.status = copy.computed ? "computed" : "unavailable";
            return copy;
        }

        private RoutePressureSummary copyForCacheHit() {
            RoutePressureSummary copy = copy();
            copy.cacheStatus = "hit";
            copy.cacheLookupStatus = "hit";
            copy.cacheReused = true;
            copy.status = copy.computed ? "cache_reused" : "cache_reused_unavailable";
            return copy;
        }

        private RoutePressureSummary copy() {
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
            for (PressureRegion region : topRegions) {
                copy.topRegions.add(region.copy());
            }
            return copy;
        }
    }

    private static final class RoutePressureCacheKey {
        private final String checkpointPath;
        private final long byteCount;
        private final String sha256;
        private final int windowWidth;
        private final int windowHeight;
        private final int maxRegions;
        private final String mode;

        private RoutePressureCacheKey(
            String checkpointPath,
            long byteCount,
            String sha256,
            int windowWidth,
            int windowHeight,
            int maxRegions,
            String mode
        ) {
            this.checkpointPath = checkpointPath;
            this.byteCount = byteCount;
            this.sha256 = sha256;
            this.windowWidth = windowWidth;
            this.windowHeight = windowHeight;
            this.maxRegions = maxRegions;
            this.mode = mode;
        }

        private static RoutePressureCacheKey unset() {
            return new RoutePressureCacheKey(
                "unavailable",
                0L,
                "0000000000000000000000000000000000000000000000000000000000000000",
                DEFAULT_ROUTE_PRESSURE_WINDOW_WIDTH,
                DEFAULT_ROUTE_PRESSURE_WINDOW_HEIGHT,
                DEFAULT_MAX_ROUTE_PRESSURE_REGIONS,
                ROUTE_PRESSURE_MODE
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
                && mode.equals(other.mode);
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
            return result;
        }
    }

    private static final class WindowKey {
        private final int xmin;
        private final int ymin;

        private WindowKey(int xmin, int ymin) {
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

    private static final class PressureWindowAccumulator {
        private final WindowKey key;
        private int usedPips;
        private final Set<String> netNames = new HashSet<>();

        private PressureWindowAccumulator(WindowKey key) {
            this.key = key;
        }
    }

    private static final class PressureRegion {
        private final String regionId;
        private final BBox bbox;
        private final int usedPipsInWindow;
        private final int uniqueNetsCrossingWindow;

        private PressureRegion(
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

        private PressureRegion copy() {
            return new PressureRegion(
                regionId,
                bbox.copy(),
                usedPipsInWindow,
                uniqueNetsCrossingWindow
            );
        }
    }

    private static final class OverlapResult {
        private boolean vivadoCollected;
        private String vivadoReason;
        private boolean routePressureComputed;
        private String routePressureReason;
        private String routePressureScope = ROUTE_PRESSURE_SCOPE;
        private String routePressureMode = ROUTE_PRESSURE_MODE;
        private String routePressureCacheStatus = "not_computed";
        private String routePressureCacheLookupStatus = "not_checked";
        private boolean routePressureCacheReused;
        private int totalGroupRoutePipsConsidered;
        private int totalWorstPathRoutePipsConsidered;
        private int resolvedCellCoordinateCount;
        private int maxOverlapRegionsPerGroup = DEFAULT_MAX_OVERLAP_REGIONS_PER_GROUP;
        private String worstPathRoutePipSetSource = "unavailable";
        private final List<VivadoOverlapArea> vivadoAreas = new ArrayList<>();
        private final List<PressureOverlapRegion> pressureRegions = new ArrayList<>();
        private final List<OverlapDiagnostic> diagnostics = new ArrayList<>();
    }

    private static final class VivadoOverlapArea {
        private final String areaId;
        private final int level;
        private final String direction;
        private final double fractionRoutePipsInside;
        private final int numPathCellsInside;
        private final int numPathRoutePipsInside;

        private VivadoOverlapArea(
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

    private static final class PressureOverlapRegion {
        private final String regionId;
        private final int pathGroupPipsInsideRegion;
        private final double fractionWorstPathPipsInside;

        private PressureOverlapRegion(
            String regionId,
            int pathGroupPipsInsideRegion,
            double fractionWorstPathPipsInside
        ) {
            this.regionId = regionId;
            this.pathGroupPipsInsideRegion = pathGroupPipsInsideRegion;
            this.fractionWorstPathPipsInside = fractionWorstPathPipsInside;
        }
    }

    private static final class OverlapDiagnostic {
        private final String candidateGroupId;
        private final String field;
        private final String reason;

        private OverlapDiagnostic(String candidateGroupId, String field, String reason) {
            this.candidateGroupId = candidateGroupId;
            this.field = field;
            this.reason = reason;
        }
    }

    private static final class RouteAvailability {
        private int netsWithPhysicalNet;
        private int netsMissingPhysicalNet;
        private int netsWithPips;
        private int netsWithoutPips;
        private int uniqueRouteTileCount;
        private int uniqueRoutePipCount;
    }

    private static final class RouteBranchObservation {
        private final String netName;
        private final String sourcePinName;
        private final String sinkPinName;
        private final int pathRank;
        private final int netIndex;

        private RouteBranchObservation(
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

    private static final class BranchKey {
        private final String netName;
        private final String sourcePinName;
        private final String sinkPinName;

        private BranchKey(String netName, String sourcePinName, String sinkPinName) {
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

    private static final class BranchAccumulator {
        private final BranchKey key;
        private int appearsInPathCount;
        private int representativePathRank = Integer.MAX_VALUE;
        private int representativeNetIndex = Integer.MAX_VALUE;

        private BranchAccumulator(BranchKey key) {
            this.key = key;
        }
    }

    private static final class RouteBranchResult {
        private int branchCandidateCount;
        private int candidateEvaluationLimit;
        private int candidateEvaluationCount;
        private int candidateOmittedBeforeEvaluationCount;
        private int evaluatedUnavailableCount;
        private int computedBranchCount;
        private int computedBranchOmittedByEmitCapCount;
        private int maxEmittedBranches;
        private int diagnosticEmitLimit;
        private int diagnosticsOmittedByCapCount;
        private int maxNetPipsForBranchGeometry;
        private int maxBranchWalkPips;
        private int partialRouteGeometryBranchCount;
        private int netPipLimitedBranchCount;
        private int branchWalkLimitedBranchCount;
        private final List<RouteBranchEvidence> branches = new ArrayList<>();
        private final List<RouteBranchGeometryFallback> geometryFallbacks = new ArrayList<>();
        private final List<RouteBranchDiagnostic> diagnostics = new ArrayList<>();

        private boolean evaluationLimited() {
            return candidateOmittedBeforeEvaluationCount > 0;
        }

        private int fullRouteGeometryBranchCount() {
            return computedBranchCount;
        }

        private int routeGeometryUnavailableBranchCount() {
            return evaluatedUnavailableCount;
        }

        private boolean routeGeometryLimited() {
            return partialRouteGeometryBranchCount > 0;
        }

        private void addDiagnostic(RouteBranchDiagnostic diagnostic) {
            if (diagnostic == null) {
                return;
            }
            if (diagnostics.size() < diagnosticEmitLimit) {
                diagnostics.add(diagnostic);
            } else {
                diagnosticsOmittedByCapCount++;
            }
        }

        private boolean sourceLimited() {
            return evaluationLimited()
                || computedBranchOmittedByEmitCapCount > 0
                || routeGeometryLimited()
                || diagnosticsOmittedByCapCount > 0;
        }

        private String status() {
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

    private static final class RouteBranchEvidence {
        private int branchIndex;
        private final String netName;
        private final String sourcePinName;
        private final String sinkPinName;
        private final int fanout;
        private final int appearsInPathCount;
        private final int representativePathRank;
        private final int representativeNetIndex;
        private final int routedLengthTiles;
        private final int directDistanceTiles;
        private final double detourRatio;
        private final List<String> routeTileKeys;
        private final List<String> routePipKeys;
        private final Map<String, Coordinate> routePipCoordinatesByKey;
        private final boolean clockLike;
        private final String sourcePinResolutionMode;
        private final String sinkPinResolutionMode;
        private final String routeGeometryStatus;
        private final String routeGeometryComputed;
        private final int netPipCount;
        private final int maxNetPipsForBranchGeometry;
        private final int maxBranchWalkPips;

        private RouteBranchEvidence(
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

    private static final class RouteBranchGeometryFallback {
        private final String netName;
        private final String sourcePinName;
        private final String sinkPinName;
        private final int fanout;
        private final int appearsInPathCount;
        private final int representativePathRank;
        private final int representativeNetIndex;
        private final int directDistanceTiles;
        private final List<String> endpointTileKeys;
        private final boolean clockLike;
        private final String sourcePinResolutionMode;
        private final String sinkPinResolutionMode;
        private final int netPipCount;
        private final int maxNetPipsForBranchGeometry;
        private final int maxBranchWalkPips;
        private final int visitedWalkPipCount;
        private final String routeGeometryStatus;
        private final String routeGeometryComputed = "partial";
        private final String reason;

        private RouteBranchGeometryFallback(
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

    private static final class RouteBranchDiagnostic {
        private final String candidateGroupId;
        private final String netName;
        private final String sourcePinName;
        private final String sinkPinName;
        private final String reason;
        private final boolean omittedFromSnapshot;
        private final int appearsInPathCount;
        private final int representativePathRank;
        private final int representativeNetIndex;
        private final int netPipCount;
        private final int maxNetPipsForBranchGeometry;
        private final int maxBranchWalkPips;
        private final int visitedWalkPipCount;

        private RouteBranchDiagnostic(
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

        private RouteBranchDiagnostic(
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

    private static final class RouteBranchComputation {
        private final RouteBranchEvidence evidence;
        private final RouteBranchGeometryFallback fallback;
        private final RouteBranchDiagnostic diagnostic;

        private RouteBranchComputation(
            RouteBranchEvidence evidence,
            RouteBranchGeometryFallback fallback,
            RouteBranchDiagnostic diagnostic
        ) {
            this.evidence = evidence;
            this.fallback = fallback;
            this.diagnostic = diagnostic;
        }

        private static RouteBranchComputation evidence(RouteBranchEvidence evidence) {
            return new RouteBranchComputation(evidence, null, null);
        }

        private static RouteBranchComputation diagnostic(RouteBranchDiagnostic diagnostic) {
            return new RouteBranchComputation(null, null, diagnostic);
        }

        private static RouteBranchComputation fallback(
            RouteBranchGeometryFallback fallback,
            RouteBranchDiagnostic diagnostic
        ) {
            return new RouteBranchComputation(null, fallback, diagnostic);
        }
    }

    private static final class RoutePinResolution {
        private final SitePinInst sitePin;
        private final String reason;
        private final String mode;

        private RoutePinResolution(SitePinInst sitePin, String reason, String mode) {
            this.sitePin = sitePin;
            this.reason = reason;
            this.mode = mode;
        }
    }

    private static final class UniquePinResolution {
        private final SitePinInst sitePin;
        private final String reason;

        private UniquePinResolution(SitePinInst sitePin, String reason) {
            this.sitePin = sitePin;
            this.reason = reason;
        }
    }

    private static final class BranchStep {
        private final Node upstreamNode;
        private final PIP pip;

        private BranchStep(Node upstreamNode, PIP pip) {
            this.upstreamNode = upstreamNode;
            this.pip = pip;
        }
    }

    private static final class RoutedNetGraph {
        private final Map<Node, BranchStep> upstreamByDownstream;
        private final boolean ambiguous;

        private RoutedNetGraph(Net net) {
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

    private static final class BranchWalk {
        private final List<PIP> pips;
        private final List<Node> nodes;
        private final int routedPathLength;
        private final boolean limited;
        private final String reason;

        private BranchWalk(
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

        private static BranchWalk full(List<PIP> pips, List<Node> nodes, int routedPathLength) {
            return new BranchWalk(pips, nodes, routedPathLength, false, "");
        }

        private static BranchWalk limited(
            List<PIP> pips,
            List<Node> nodes,
            int routedPathLength,
            String reason
        ) {
            return new BranchWalk(pips, nodes, routedPathLength, true, reason);
        }
    }

    private static final class Unresolved {
        private final String name;
        private final String reason;

        private Unresolved(String name, String reason) {
            this.name = name;
            this.reason = reason;
        }
    }

    private static final class PinResolution {
        private final SitePinInst sitePin;
        private final String reason;

        private PinResolution(SitePinInst sitePin, String reason) {
            this.sitePin = sitePin;
            this.reason = reason;
        }
    }

    private static final class Diagnostic {
        private final String field;
        private final String reason;

        private Diagnostic(String field, String reason) {
            this.field = field;
            this.reason = reason;
        }
    }

    private static final class Summary {
        private int groupsWithUnresolvedObjects;
        private int totalUnresolvedPins;
        private int totalUnresolvedCells;
        private int totalUnresolvedNets;
    }
}
