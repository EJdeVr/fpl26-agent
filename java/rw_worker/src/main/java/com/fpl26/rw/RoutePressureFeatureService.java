package com.fpl26.rw;

import static com.fpl26.rw.CandidateGroupConstants.*;

import com.xilinx.rapidwright.design.Design;

import java.nio.file.Path;

public final class RoutePressureFeatureService {
    private final DcpStore store;
    private final RoutePressureService routePressureService;
    private final CandidateGroupJsonWriter writer;

    public RoutePressureFeatureService(DcpStore store) {
        this.store = store;
        this.routePressureService = new RoutePressureService();
        this.writer = new CandidateGroupJsonWriter();
    }

    public String computeRoutePressureFeatures(String paramsJson) {
        String checkpointJson = JsonSupport.requiredObjectField(paramsJson, "checkpoint");
        Path checkpointPath = Path.of(
            JsonSupport.requiredStringField(checkpointJson, "path")
        ).toAbsolutePath().normalize();
        long expectedByteCount = JsonSupport.requiredStrictLongField(
            checkpointJson,
            "byte_count"
        );
        String expectedSha256 = JsonSupport.requiredStringField(checkpointJson, "sha256");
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

        EnrichmentOptions options = new EnrichmentOptions(
            DEFAULT_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT,
            DEFAULT_MAX_ROUTE_BRANCHES_PER_GROUP,
            DEFAULT_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT,
            DEFAULT_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY,
            DEFAULT_MAX_BRANCH_WALK_PIPS,
            DEFAULT_HOT_NET_EVALUATION_LIMIT,
            DEFAULT_MAX_HOT_NETS_PER_GROUP,
            DEFAULT_MAX_HOT_NET_SINK_PINS,
            DEFAULT_MAX_FANOUT_DIAGNOSTICS_PER_GROUP,
            routePressureWindowWidth,
            routePressureWindowHeight,
            maxRoutePressureRegions,
            DEFAULT_MAX_OVERLAP_REGIONS_PER_GROUP,
            DEFAULT_CLB_HEADROOM_EXPANSION_TILES
        );
        Design design = store.requireCurrentForIdentity(
            checkpointPath,
            expectedByteCount,
            expectedSha256
        );
        String scopeJson = JsonSupport.optionalObjectField(paramsJson, "scope");
        RoutePressureSummary routePressure;
        if (scopeJson.isEmpty()) {
            routePressure = routePressureService.forCheckpoint(
                design,
                checkpointPath,
                expectedByteCount,
                expectedSha256,
                options
            );
        } else {
            String mode = JsonSupport.requiredStringField(scopeJson, "mode");
            if (!ROUTE_PRESSURE_MODE_PATH_GROUP.equals(mode)) {
                throw new IllegalArgumentException("unsupported route pressure scope mode: " + mode);
            }
            String groupId = JsonSupport.requiredStringField(scopeJson, "group_id");
            int expansionTiles = JsonSupport.optionalIntField(scopeJson, "expansion_tiles", 20);
            if (expansionTiles < 0) {
                throw new IllegalArgumentException("expansion_tiles must be non-negative");
            }
            BBox regionBBox = parseBBox(
                JsonSupport.requiredObjectField(scopeJson, "bbox_tiles")
            );
            routePressure = routePressureService.forRegion(
                design,
                checkpointPath,
                expectedByteCount,
                expectedSha256,
                options,
                regionBBox,
                groupId,
                expansionTiles
            );
        }
        return writer.buildRoutePressureFeatureFields(
            checkpointPath,
            expectedByteCount,
            expectedSha256,
            routePressure
        );
    }

    private static BBox parseBBox(String bboxJson) {
        int xmin = JsonSupport.requiredStrictIntField(bboxJson, "xmin");
        int xmax = JsonSupport.requiredStrictIntField(bboxJson, "xmax");
        int ymin = JsonSupport.requiredStrictIntField(bboxJson, "ymin");
        int ymax = JsonSupport.requiredStrictIntField(bboxJson, "ymax");
        if (xmin < 0 || ymin < 0 || xmax < xmin || ymax < ymin) {
            throw new IllegalArgumentException("bbox_tiles must have non-negative non-inverted bounds");
        }
        BBox bbox = new BBox();
        bbox.include(xmin, ymin);
        bbox.include(xmax, ymax);
        return bbox;
    }
}
