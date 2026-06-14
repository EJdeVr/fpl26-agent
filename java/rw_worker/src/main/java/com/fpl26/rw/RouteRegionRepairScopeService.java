package com.fpl26.rw;

import com.fpl26.rw.edit.EditJson;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Tile;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

final class RouteRegionRepairScopeService {
    private static final int DEFAULT_MAX_PATHS_PER_GROUP = 8;
    private static final int DEFAULT_MAX_RIPUP_NETS = 256;
    private static final int DEFAULT_MAX_NET_LOADS = 128;
    private static final int DEFAULT_ROUTE_HALO_TILES = 1;
    private static final int MAX_NET_PIPS_FOR_BRANCH_GEOMETRY = 65536;
    private static final int MAX_BRANCH_WALK_PIPS = 32768;
    private static final List<String> RIPUP_MODES = List.of(
        "path_nets",
        "shared_route_region",
        "route_halo"
    );
    private static final BranchGeometryService BRANCH_GEOMETRY_SERVICE =
        new BranchGeometryService();

    private final DcpStore dcpStore;

    RouteRegionRepairScopeService(DcpStore dcpStore) {
        this.dcpStore = dcpStore;
    }

    String planRouteRegionRepairScope(String paramsJson) {
        Design design = dcpStore.requireCurrentDesign();
        DcpAnalysisCache analysisCache = new DcpAnalysisCache();
        Map<String, Object> params = parseObject(paramsJson, "route region repair params");
        Map<String, Object> featureSnapshot = objectField(params, "feature_snapshot");
        Request request = Request.from(params);
        List<Map<String, Object>> groups = targetGroups(featureSnapshot, request.groupIds);
        List<Map<String, Object>> seedPaths = selectedSeedPaths(groups, request.maxPathsPerGroup);
        if (seedPaths.isEmpty()) {
            throw new IllegalArgumentException("route region repair found no selected seed paths");
        }

        SeedPathBranchResolver.ResolutionReport resolverReport =
            SeedPathBranchResolver.resolve(design, seedPathRequestJson(seedPaths));
        LinkedHashSet<String> pathNets = new LinkedHashSet<>();
        LinkedHashMap<String, Net> coreNets = new LinkedHashMap<>();
        LinkedHashSet<TilePoint> coreTiles = new LinkedHashSet<>();
        LinkedHashSet<String> rejectedNets = new LinkedHashSet<>();

        for (SeedPathBranchResolver.ResolvedSegment segment : resolverReport.resolvedSegments) {
            Net net = resolveNet(design, segment.netName);
            if (!safeRipupNet(net, request.maxNetLoads)) {
                rejectedNets.add(reason(segment.netName, "unsafe_or_unresolved_path_net"));
                continue;
            }
            if (pathNets.add(net.getName())) {
                coreNets.put(net.getName(), net);
                int beforeTiles = coreTiles.size();
                addBranchTiles(
                    design,
                    analysisCache,
                    segment,
                    coreTiles
                );
                if (coreTiles.size() == beforeTiles) {
                    addNetTiles(net, coreTiles);
                }
            }
        }
        if (pathNets.isEmpty()) {
            throw new IllegalArgumentException("route region repair resolved no safe path nets");
        }

        LinkedHashSet<String> sharedRegionNets = new LinkedHashSet<>();
        LinkedHashSet<String> routeHaloNets = new LinkedHashSet<>();
        if (!"path_nets".equals(request.ripupMode)) {
            addRegionNets(
                design,
                coreTiles,
                0,
                request.maxNetLoads,
                pathNets,
                sharedRegionNets
            );
        }
        if ("route_halo".equals(request.ripupMode)) {
            addRegionNets(
                design,
                coreTiles,
                request.routeHaloTiles,
                request.maxNetLoads,
                pathNets,
                routeHaloNets
            );
            routeHaloNets.removeAll(sharedRegionNets);
        }

        LinkedHashSet<String> ripupNets = new LinkedHashSet<>();
        ripupNets.addAll(pathNets);
        if ("shared_route_region".equals(request.ripupMode)
            || "route_halo".equals(request.ripupMode)) {
            ripupNets.addAll(sharedRegionNets);
        }
        if ("route_halo".equals(request.ripupMode)) {
            ripupNets.addAll(routeHaloNets);
        }
        List<String> cappedRipupNets = capped(ripupNets, request.maxRipupNets);
        if (cappedRipupNets.isEmpty()) {
            throw new IllegalArgumentException("route region repair produced no ripup nets");
        }

        Map<String, Object> response = new LinkedHashMap<>();
        response.put("status", "ok");
        response.put("recipe", "route_region_repair_v1");
        response.put("group_ids", groupIds(groups));
        response.put("ripup_mode", request.ripupMode);
        response.put("max_paths_per_group", request.maxPathsPerGroup);
        response.put("ripup_nets", cappedRipupNets);
        response.put("path_nets", new ArrayList<>(pathNets));
        response.put("shared_route_region_nets", new ArrayList<>(sharedRegionNets));
        response.put("route_halo_nets", new ArrayList<>(routeHaloNets));
        response.put("rejected_nets", new ArrayList<>(rejectedNets));
        response.put("resolution_summary", parseObject(resolverReport.toSummaryJsonObject(), "resolution_summary"));
        response.put("counts", Map.of(
            "selected_groups", groups.size(),
            "selected_seed_paths", seedPaths.size(),
            "resolved_segments", resolverReport.resolvedSegmentCount,
            "core_route_tiles", coreTiles.size(),
            "path_nets", pathNets.size(),
            "shared_route_region_nets", sharedRegionNets.size(),
            "route_halo_nets", routeHaloNets.size(),
            "ripup_nets_before_cap", ripupNets.size(),
            "ripup_nets", cappedRipupNets.size()
        ));
        response.put("limits", Map.of(
            "max_ripup_nets", request.maxRipupNets,
            "max_net_loads", request.maxNetLoads,
            "route_halo_tiles", request.routeHaloTiles
        ));
        response.put("repair_scope", Map.of(
            "mode", "route_design_delay_selected_nets",
            "net_names", cappedRipupNets
        ));
        return unwrap(EditJson.jsonValue(response, false));
    }

    private static List<Map<String, Object>> selectedSeedPaths(
        List<Map<String, Object>> groups,
        int maxPathsPerGroup
    ) {
        List<Map<String, Object>> selected = new ArrayList<>();
        for (Map<String, Object> group : groups) {
            List<Map<String, Object>> paths = mapList(group.get("covered_seed_paths"));
            paths.sort(Comparator
                .comparingInt(RouteRegionRepairScopeService::pathRank)
                .thenComparing(path -> stringFieldWithDefault(path, "path_id", "")));
            int count = 0;
            for (Map<String, Object> path : paths) {
                if (count >= maxPathsPerGroup) {
                    break;
                }
                if (stringList(path.get("ordered_pins")).size() < 2) {
                    continue;
                }
                selected.add(path);
                count++;
            }
        }
        return selected;
    }

    private static String seedPathRequestJson(List<Map<String, Object>> seedPaths) {
        List<Map<String, Object>> normalized = new ArrayList<>();
        int fallbackId = 0;
        for (Map<String, Object> path : seedPaths) {
            List<String> orderedPins = stringList(path.get("ordered_pins"));
            if (orderedPins.size() < 2) {
                continue;
            }
            Map<String, Object> item = new LinkedHashMap<>();
            String pathId = stringFieldWithDefault(path, "path_id", "");
            if (pathId.isEmpty()) {
                pathId = "path_" + fallbackId;
            }
            fallbackId++;
            item.put("path_id", pathId);
            item.put("path_rank", pathRank(path));
            item.put("slack_ns", numberField(path, "slack_ns", "slack"));
            item.put("timing_startpoint_pin", stringFieldWithDefault(path, "timing_startpoint_pin", orderedPins.get(0)));
            item.put(
                "timing_endpoint_pin",
                stringFieldWithDefault(path, "timing_endpoint_pin", orderedPins.get(orderedPins.size() - 1))
            );
            item.put("ordered_pins", orderedPins);
            normalized.add(item);
        }
        return "{\"seed_paths\":" + EditJson.jsonValue(normalized, false) + "}";
    }

    private static void addRegionNets(
        Design design,
        Set<TilePoint> coreTiles,
        int radiusTiles,
        int maxNetLoads,
        Set<String> excluded,
        Set<String> output
    ) {
        if (coreTiles.isEmpty()) {
            return;
        }
        for (Net net : design.getNets()) {
            if (net == null || excluded.contains(net.getName()) || !safeRipupNet(net, maxNetLoads)) {
                continue;
            }
            List<PIP> pips = safePips(net);
            if (pips.isEmpty()) {
                continue;
            }
            for (PIP pip : pips) {
                Tile tile = pip == null ? null : pip.getTile();
                if (tile != null && nearCoreTile(tile, coreTiles, radiusTiles)) {
                    output.add(net.getName());
                    break;
                }
            }
        }
    }

    private static boolean nearCoreTile(Tile tile, Set<TilePoint> coreTiles, int radiusTiles) {
        TilePoint point = new TilePoint(tile);
        for (TilePoint core : coreTiles) {
            if (Math.abs(point.column - core.column) <= radiusTiles
                && Math.abs(point.row - core.row) <= radiusTiles) {
                return true;
            }
        }
        return false;
    }

    private static void addNetTiles(Net net, Set<TilePoint> output) {
        for (PIP pip : safePips(net)) {
            Tile tile = pip == null ? null : pip.getTile();
            if (tile != null) {
                output.add(new TilePoint(tile));
            }
        }
    }

    private static void addBranchTiles(
        Design design,
        DcpAnalysisCache analysisCache,
        SeedPathBranchResolver.ResolvedSegment segment,
        Set<TilePoint> output
    ) {
        BranchGeometry geometry = BRANCH_GEOMETRY_SERVICE.compute(
            design,
            analysisCache,
            segment.netName,
            segment.sourcePin,
            segment.sinkPin,
            MAX_NET_PIPS_FOR_BRANCH_GEOMETRY,
            MAX_BRANCH_WALK_PIPS
        );
        if (!BranchGeometry.STATUS_RESOLVED.equals(geometry.status)) {
            return;
        }
        if (geometry.sourceSitePin != null && geometry.sourceSitePin.getTile() != null) {
            output.add(new TilePoint(geometry.sourceSitePin.getTile()));
        }
        if (geometry.sinkSitePin != null && geometry.sinkSitePin.getTile() != null) {
            output.add(new TilePoint(geometry.sinkSitePin.getTile()));
        }
        BranchWalk walk = geometry.walk;
        if (walk == null) {
            return;
        }
        for (PIP pip : walk.pips) {
            Tile tile = pip == null ? null : pip.getTile();
            if (tile != null) {
                output.add(new TilePoint(tile));
            }
        }
    }

    private static boolean safeRipupNet(Net net, int maxNetLoads) {
        if (net == null || net.isStaticNet() || net.isClockNet()) {
            return false;
        }
        String name = upper(net.getName());
        if (name.contains("CLK") || name.contains("CLOCK") || name.contains("RESET")
            || name.contains("RST") || name.contains("GND") || name.contains("VCC")
            || name.contains("CONST") || name.contains("DEBUG") || name.contains("ILA")) {
            return false;
        }
        if (Math.max(0, net.getFanOut()) > maxNetLoads) {
            return false;
        }
        if (safePips(net).isEmpty()) {
            return false;
        }
        return true;
    }

    private static Net resolveNet(Design design, String netName) {
        if (netName == null || netName.isBlank()) {
            return null;
        }
        Net direct = design.getNet(netName);
        if (direct != null) {
            return direct;
        }
        return null;
    }

    private static List<PIP> safePips(Net net) {
        if (net == null || net.getPIPs() == null) {
            return List.of();
        }
        return net.getPIPs();
    }

    private static List<Map<String, Object>> targetGroups(
        Map<String, Object> featureSnapshot,
        List<String> requestedGroups
    ) {
        Map<String, Object> snapshot = objectField(featureSnapshot, "candidate_path_group_snapshot");
        List<Map<String, Object>> groups = mapList(snapshot.get("candidate_path_groups"));
        if (groups.isEmpty()) {
            throw new IllegalArgumentException("route region repair requires candidate path groups");
        }
        if (requestedGroups.isEmpty()) {
            String current = optionalString(snapshot, "current_most_critical_group_id");
            if (!current.isEmpty()) {
                for (Map<String, Object> group : groups) {
                    if (current.equals(optionalString(group, "candidate_group_id"))) {
                        return List.of(group);
                    }
                }
            }
            return List.of(groups.get(0));
        }
        List<Map<String, Object>> selected = new ArrayList<>();
        for (String groupId : requestedGroups) {
            for (Map<String, Object> group : groups) {
                if (groupId.equals(optionalString(group, "candidate_group_id"))) {
                    selected.add(group);
                    break;
                }
            }
        }
        if (selected.isEmpty()) {
            throw new IllegalArgumentException("route region repair target groups not found: " + requestedGroups);
        }
        return selected;
    }

    private static List<String> groupIds(List<Map<String, Object>> groups) {
        List<String> ids = new ArrayList<>();
        for (Map<String, Object> group : groups) {
            String id = optionalString(group, "candidate_group_id");
            if (!id.isEmpty()) {
                ids.add(id);
            }
        }
        return ids;
    }

    private static List<String> capped(Set<String> values, int limit) {
        List<String> result = new ArrayList<>();
        for (String value : values) {
            if (result.size() >= limit) {
                break;
            }
            if (value != null && !value.isBlank()) {
                result.add(value);
            }
        }
        return result;
    }

    private static Map<String, Object> parseObject(String json, String name) {
        Object parsed = EditJson.SimpleJsonParser.parse(json);
        if (!(parsed instanceof Map<?, ?> parsedMap)) {
            throw new IllegalArgumentException(name + " must be a JSON object");
        }
        Map<String, Object> values = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
            values.put(String.valueOf(entry.getKey()), entry.getValue());
        }
        return values;
    }

    private static Map<String, Object> objectField(Map<String, Object> values, String key) {
        Object value = values.get(key);
        if (!(value instanceof Map<?, ?> mapValue)) {
            throw new IllegalArgumentException("route region repair field must be an object: " + key);
        }
        Map<String, Object> result = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : mapValue.entrySet()) {
            result.put(String.valueOf(entry.getKey()), entry.getValue());
        }
        return result;
    }

    private static List<Map<String, Object>> mapList(Object value) {
        if (!(value instanceof List<?> list)) {
            return List.of();
        }
        List<Map<String, Object>> result = new ArrayList<>();
        for (Object item : list) {
            if (item instanceof Map<?, ?> mapValue) {
                Map<String, Object> entry = new LinkedHashMap<>();
                for (Map.Entry<?, ?> mapEntry : mapValue.entrySet()) {
                    entry.put(String.valueOf(mapEntry.getKey()), mapEntry.getValue());
                }
                result.add(entry);
            }
        }
        return result;
    }

    private static List<String> stringList(Object value) {
        if (!(value instanceof List<?> list)) {
            return List.of();
        }
        List<String> result = new ArrayList<>();
        for (Object item : list) {
            if (item instanceof String text && !text.isBlank()) {
                result.add(text);
            }
        }
        return result;
    }

    private static List<String> optionalStringList(Map<String, Object> values, String key) {
        List<String> result = new ArrayList<>();
        for (String value : stringList(values.get(key))) {
            if (!value.isBlank()) {
                result.add(value);
            }
        }
        return result;
    }

    private static String optionalString(Map<String, Object> values, String key) {
        Object value = values.get(key);
        return value instanceof String text ? text : "";
    }

    private static String stringFieldWithDefault(Map<String, Object> values, String key, String defaultValue) {
        String value = optionalString(values, key);
        return value.isEmpty() ? defaultValue : value;
    }

    private static int intField(Map<String, Object> values, String key, int defaultValue) {
        Object value = values.get(key);
        if (value instanceof Number number) {
            return number.intValue();
        }
        return defaultValue;
    }

    private static double numberField(Map<String, Object> values, String primary, String secondary) {
        Object value = values.get(primary);
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        value = values.get(secondary);
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        return 0.0;
    }

    private static int pathRank(Map<String, Object> path) {
        return Math.max(1, intField(path, "path_rank", intField(path, "rank", 999999)));
    }

    private static String upper(String value) {
        return value == null ? "" : value.toUpperCase(Locale.ROOT);
    }

    private static String reason(String name, String reason) {
        return name + ":" + reason;
    }

    private static String unwrap(String objectJson) {
        return objectJson.substring(1, objectJson.length() - 1);
    }

    private static final class Request {
        private final List<String> groupIds;
        private final String ripupMode;
        private final int maxPathsPerGroup;
        private final int maxRipupNets;
        private final int maxNetLoads;
        private final int routeHaloTiles;

        private Request(
            List<String> groupIds,
            String ripupMode,
            int maxPathsPerGroup,
            int maxRipupNets,
            int maxNetLoads,
            int routeHaloTiles
        ) {
            this.groupIds = groupIds;
            this.ripupMode = ripupMode;
            this.maxPathsPerGroup = maxPathsPerGroup;
            this.maxRipupNets = maxRipupNets;
            this.maxNetLoads = maxNetLoads;
            this.routeHaloTiles = routeHaloTiles;
        }

        private static Request from(Map<String, Object> params) {
            List<String> groupIds = optionalStringList(params, "group_ids");
            String ripupMode = optionalString(params, "ripup_mode");
            if (ripupMode.isEmpty()) {
                ripupMode = "shared_route_region";
            }
            if (!RIPUP_MODES.contains(ripupMode)) {
                throw new IllegalArgumentException("unsupported route region ripup_mode: " + ripupMode);
            }
            int maxPaths = intField(params, "max_paths_per_group", DEFAULT_MAX_PATHS_PER_GROUP);
            int maxRipupNets = intField(params, "max_ripup_nets", DEFAULT_MAX_RIPUP_NETS);
            int maxNetLoads = intField(params, "max_net_loads", DEFAULT_MAX_NET_LOADS);
            int routeHaloTiles = intField(params, "route_halo_tiles", DEFAULT_ROUTE_HALO_TILES);
            if (maxPaths < 1 || maxRipupNets < 1 || maxNetLoads < 1 || routeHaloTiles < 0) {
                throw new IllegalArgumentException("route region repair limits are invalid");
            }
            return new Request(groupIds, ripupMode, maxPaths, maxRipupNets, maxNetLoads, routeHaloTiles);
        }
    }

    private static final class TilePoint {
        private final int column;
        private final int row;

        private TilePoint(Tile tile) {
            this.column = tile.getColumn();
            this.row = tile.getRow();
        }

        @Override
        public boolean equals(Object other) {
            if (!(other instanceof TilePoint point)) {
                return false;
            }
            return column == point.column && row == point.row;
        }

        @Override
        public int hashCode() {
            return (31 * column) + row;
        }
    }
}
