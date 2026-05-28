package com.fpl26.rw;

import static com.fpl26.rw.CandidateGroupConstants.*;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

final class CandidateGroupInputParser {
    CandidateGroupRequest parse(String paramsJson) {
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

        List<GroupInput> groups = new ArrayList<>();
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
            groups.add(input);
        }
        return new CandidateGroupRequest(
            checkpointPath,
            expectedByteCount,
            expectedSha256,
            mappingOnly,
            targetClock,
            highFanoutMin,
            options,
            vivadoCongestionSummary,
            groups
        );
    }

    private static GroupInput parseGroupInput(String groupJson) {
        String groupKind = JsonSupport.optionalStringField(groupJson, "group_kind");
        String selectorJson = JsonSupport.optionalObjectField(groupJson, "selector");
        if (!selectorJson.isEmpty()) {
            throw new IllegalArgumentException("candidate group selector is no longer supported");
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

    private static boolean isSupportedGroupKind(String groupKind) {
        return GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER.equals(groupKind)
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


}
