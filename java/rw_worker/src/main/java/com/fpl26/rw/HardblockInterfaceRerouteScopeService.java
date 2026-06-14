package com.fpl26.rw;

import com.fpl26.rw.edit.EditJson;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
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

final class HardblockInterfaceRerouteScopeService {
    private static final int DEFAULT_MAX_PATHS_PER_GROUP = 8;
    private static final int DEFAULT_MAX_RIPUP_NETS = 512;
    private static final int DEFAULT_MAX_NET_LOADS = 256;
    private static final int DEFAULT_SOFT_CONTEXT_SEGMENTS = 2;
    private static final int DEFAULT_ROUTE_HALO_TILES = 0;
    private static final int MAX_NET_PIPS_FOR_BRANCH_GEOMETRY = 65536;
    private static final int MAX_BRANCH_WALK_PIPS = 32768;
    private static final BranchGeometryService BRANCH_GEOMETRY_SERVICE =
        new BranchGeometryService();

    private final DcpStore dcpStore;

    HardblockInterfaceRerouteScopeService(DcpStore dcpStore) {
        this.dcpStore = dcpStore;
    }

    String planHardblockInterfaceRerouteScope(String paramsJson) {
        Design design = dcpStore.requireCurrentDesign();
        DcpAnalysisCache analysisCache = new DcpAnalysisCache();
        Map<String, Object> params = parseObject(paramsJson, "hardblock interface reroute params");
        Map<String, Object> featureSnapshot = objectField(params, "feature_snapshot");
        Request request = Request.from(params);
        List<Map<String, Object>> groups = targetGroups(featureSnapshot, request.groupIds);
        List<Map<String, Object>> seedPaths = selectedHardblockSeedPaths(design, groups, request.maxPathsPerGroup);
        if (seedPaths.isEmpty()) {
            throw new IllegalArgumentException("hardblock interface reroute found no hardblock-touching seed paths");
        }

        SeedPathBranchResolver.ResolutionReport resolverReport =
            SeedPathBranchResolver.resolve(design, seedPathRequestJson(seedPaths));
        Map<String, List<SeedPathBranchResolver.ResolvedSegment>> byPath =
            segmentsByPath(resolverReport.resolvedSegments);
        LinkedHashSet<String> interfaceNets = new LinkedHashSet<>();
        LinkedHashSet<String> criticalSoftNets = new LinkedHashSet<>();
        LinkedHashSet<String> routeHaloNets = new LinkedHashSet<>();
        LinkedHashSet<String> rejectedNets = new LinkedHashSet<>();
        LinkedHashSet<TilePoint> anchorTiles = new LinkedHashSet<>();
        int interfaceSegmentCount = 0;

        for (List<SeedPathBranchResolver.ResolvedSegment> segments : byPath.values()) {
            List<Integer> interfaceIndexes = new ArrayList<>();
            for (int index = 0; index < segments.size(); index++) {
                SeedPathBranchResolver.ResolvedSegment segment = segments.get(index);
                Net net = resolveNet(design, segment.netName);
                if (!safeRipupNet(net, request.maxNetLoads)) {
                    rejectedNets.add(reason(segment.netName, "unsafe_or_unresolved_path_net"));
                    continue;
                }
                if (touchesHardblock(net)) {
                    interfaceIndexes.add(index);
                    interfaceSegmentCount++;
                    interfaceNets.add(net.getName());
                    addHardblockPinTiles(net, anchorTiles);
                    addBranchTiles(design, analysisCache, segment, anchorTiles);
                }
            }
            for (int interfaceIndex : interfaceIndexes) {
                int first = Math.max(0, interfaceIndex - request.softContextSegments);
                int last = Math.min(segments.size() - 1, interfaceIndex + request.softContextSegments);
                for (int index = first; index <= last; index++) {
                    SeedPathBranchResolver.ResolvedSegment segment = segments.get(index);
                    Net net = resolveNet(design, segment.netName);
                    if (!safeRipupNet(net, request.maxNetLoads)) {
                        rejectedNets.add(reason(segment.netName, "unsafe_or_unresolved_context_net"));
                        continue;
                    }
                    if (!touchesHardblock(net)) {
                        criticalSoftNets.add(net.getName());
                    }
                    addBranchTiles(design, analysisCache, segment, anchorTiles);
                }
            }
        }
        if (interfaceNets.isEmpty()) {
            throw new IllegalArgumentException("hardblock interface reroute found no safe hardblock interface nets");
        }

        addRouteHaloNets(
            design,
            anchorTiles,
            request.routeHaloTiles,
            request.maxNetLoads,
            interfaceNets,
            criticalSoftNets,
            routeHaloNets
        );

        LinkedHashSet<String> ripupNets = new LinkedHashSet<>();
        ripupNets.addAll(interfaceNets);
        ripupNets.addAll(criticalSoftNets);
        ripupNets.addAll(routeHaloNets);
        List<String> cappedRipupNets = capped(ripupNets, request.maxRipupNets);
        if (cappedRipupNets.isEmpty()) {
            throw new IllegalArgumentException("hardblock interface reroute produced no ripup nets");
        }

        Map<String, Object> response = new LinkedHashMap<>();
        response.put("status", "ok");
        response.put("recipe", "hardblock_interface_reroute_only_v1");
        response.put("group_ids", groupIds(groups));
        response.put("max_paths_per_group", request.maxPathsPerGroup);
        response.put("ripup_nets", cappedRipupNets);
        response.put("interface_nets", new ArrayList<>(interfaceNets));
        response.put("critical_soft_nets", new ArrayList<>(criticalSoftNets));
        response.put("route_halo_nets", new ArrayList<>(routeHaloNets));
        response.put("rejected_nets", new ArrayList<>(rejectedNets));
        response.put("resolution_summary", parseObject(resolverReport.toSummaryJsonObject(), "resolution_summary"));
        response.put("counts", Map.of(
            "selected_groups", groups.size(),
            "selected_seed_paths", seedPaths.size(),
            "resolved_segments", resolverReport.resolvedSegmentCount,
            "interface_segments", interfaceSegmentCount,
            "anchor_route_tiles", anchorTiles.size(),
            "interface_nets", interfaceNets.size(),
            "critical_soft_nets", criticalSoftNets.size(),
            "route_halo_nets", routeHaloNets.size(),
            "ripup_nets_before_cap", ripupNets.size(),
            "ripup_nets", cappedRipupNets.size()
        ));
        response.put("limits", Map.of(
            "max_ripup_nets", request.maxRipupNets,
            "max_net_loads", request.maxNetLoads,
            "soft_context_segments", request.softContextSegments,
            "route_halo_tiles", request.routeHaloTiles
        ));
        response.put("repair_scope", Map.of(
            "mode", "route_design_delay_selected_nets",
            "net_names", cappedRipupNets
        ));
        return unwrap(EditJson.jsonValue(response, false));
    }

    private static List<Map<String, Object>> selectedHardblockSeedPaths(
        Design design,
        List<Map<String, Object>> groups,
        int maxPathsPerGroup
    ) {
        List<Map<String, Object>> selected = new ArrayList<>();
        for (Map<String, Object> group : groups) {
            List<Map<String, Object>> paths = mapList(group.get("covered_seed_paths"));
            paths.sort(Comparator
                .comparingInt(HardblockInterfaceRerouteScopeService::pathRank)
                .thenComparing(path -> stringFieldWithDefault(path, "path_id", "")));
            int count = 0;
            for (Map<String, Object> path : paths) {
                if (count >= maxPathsPerGroup) {
                    break;
                }
                if (stringList(path.get("ordered_pins")).size() < 2 || !pathTouchesHardblock(design, path)) {
                    continue;
                }
                selected.add(path);
                count++;
            }
        }
        return selected;
    }

    private static boolean pathTouchesHardblock(Design design, Map<String, Object> path) {
        for (String cellName : stringList(path.get("ordered_cells"))) {
            Cell cell = resolveCell(design, cellName);
            if (isHardblockCell(cell)) {
                return true;
            }
        }
        return false;
    }

    private static Map<String, List<SeedPathBranchResolver.ResolvedSegment>> segmentsByPath(
        List<SeedPathBranchResolver.ResolvedSegment> segments
    ) {
        Map<String, List<SeedPathBranchResolver.ResolvedSegment>> byPath = new LinkedHashMap<>();
        for (SeedPathBranchResolver.ResolvedSegment segment : segments) {
            byPath.computeIfAbsent(segment.pathId, ignored -> new ArrayList<>()).add(segment);
        }
        for (List<SeedPathBranchResolver.ResolvedSegment> pathSegments : byPath.values()) {
            pathSegments.sort(Comparator.comparingInt(segment -> segment.segmentIndex));
        }
        return byPath;
    }

    private static void addRouteHaloNets(
        Design design,
        Set<TilePoint> anchorTiles,
        int routeHaloTiles,
        int maxNetLoads,
        Set<String> interfaceNets,
        Set<String> criticalSoftNets,
        Set<String> output
    ) {
        if (anchorTiles.isEmpty() || routeHaloTiles <= 0) {
            return;
        }
        for (Net net : design.getNets()) {
            if (net == null
                || interfaceNets.contains(net.getName())
                || criticalSoftNets.contains(net.getName())
                || !safeRipupNet(net, maxNetLoads)
                || safePips(net).isEmpty()) {
                continue;
            }
            for (PIP pip : safePips(net)) {
                Tile tile = pip == null ? null : pip.getTile();
                if (tile != null && nearAnchorTile(tile, anchorTiles, routeHaloTiles)) {
                    output.add(net.getName());
                    break;
                }
            }
        }
    }

    private static boolean nearAnchorTile(Tile tile, Set<TilePoint> anchorTiles, int routeHaloTiles) {
        TilePoint point = new TilePoint(tile);
        for (TilePoint anchor : anchorTiles) {
            if (Math.abs(point.column - anchor.column) <= routeHaloTiles
                && Math.abs(point.row - anchor.row) <= routeHaloTiles) {
                return true;
            }
        }
        return false;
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

    private static void addHardblockPinTiles(Net net, Set<TilePoint> output) {
        for (SitePinInst pin : safePins(net)) {
            SiteInst site = pin == null ? null : pin.getSiteInst();
            if (site != null && isHardblockSite(site) && pin.getTile() != null) {
                output.add(new TilePoint(pin.getTile()));
            }
        }
    }

    private static boolean touchesHardblock(Net net) {
        for (SitePinInst pin : safePins(net)) {
            SiteInst site = pin == null ? null : pin.getSiteInst();
            if (site != null && isHardblockSite(site)) {
                return true;
            }
        }
        return false;
    }

    private static boolean safeRipupNet(Net net, int maxNetLoads) {
        if (net == null || net.getName() == null || net.getName().isBlank()) {
            return false;
        }
        if (net.isStaticNet() || net.isClockNet()) {
            return false;
        }
        String name = lower(net.getName());
        if (name.contains("clk") || name.contains("clock") || name.contains("reset")
            || name.contains("rst") || name.contains("clear") || name.contains("preset")
            || name.contains("debug") || name.contains("ila") || name.contains("global_used")
            || name.equals("gnd") || name.equals("vcc") || name.contains("<const")) {
            return false;
        }
        if (Math.max(0, net.getFanOut()) > maxNetLoads) {
            return false;
        }
        return !safePips(net).isEmpty();
    }

    private static List<SitePinInst> safePins(Net net) {
        if (net == null) {
            return List.of();
        }
        List<SitePinInst> pins = new ArrayList<>();
        SitePinInst source = net.getSource();
        if (source != null) {
            pins.add(source);
        }
        List<SitePinInst> sinks = net.getSinkPins();
        if (sinks != null) {
            pins.addAll(sinks);
        }
        return pins;
    }

    private static List<PIP> safePips(Net net) {
        if (net == null || net.getPIPs() == null) {
            return List.of();
        }
        return net.getPIPs();
    }

    private static Cell resolveCell(Design design, String name) {
        if (name == null || name.isBlank()) {
            return null;
        }
        try {
            return design.getCell(name);
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static Net resolveNet(Design design, String name) {
        if (name == null || name.isBlank()) {
            return null;
        }
        try {
            return design.getNet(name);
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static boolean isHardblockCell(Cell cell) {
        if (cell == null) {
            return false;
        }
        String type = upper(cell.getType());
        return type.contains("URAM") || type.contains("RAMB") || type.contains("DSP");
    }

    private static boolean isHardblockSite(SiteInst site) {
        if (site == null || site.getSite() == null) {
            return false;
        }
        String type = upper(site.getSiteTypeEnum().name());
        String name = upper(site.getSiteName());
        return type.contains("URAM")
            || type.contains("RAMB")
            || type.contains("DSP")
            || name.contains("URAM")
            || name.contains("RAMB")
            || name.contains("DSP");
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

    private static List<Map<String, Object>> targetGroups(
        Map<String, Object> featureSnapshot,
        List<String> requestedGroups
    ) {
        Map<String, Object> snapshot = objectField(featureSnapshot, "candidate_path_group_snapshot");
        List<Map<String, Object>> groups = mapList(snapshot.get("candidate_path_groups"));
        if (groups.isEmpty()) {
            throw new IllegalArgumentException("hardblock interface reroute requires candidate path groups");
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
            throw new IllegalArgumentException("hardblock interface reroute target groups not found: " + requestedGroups);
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
            throw new IllegalArgumentException("hardblock interface reroute field must be an object: " + key);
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

    private static String lower(String value) {
        return value == null ? "" : value.toLowerCase(Locale.ROOT);
    }

    private static String reason(String name, String reason) {
        return name + ":" + reason;
    }

    private static String unwrap(String objectJson) {
        return objectJson.substring(1, objectJson.length() - 1);
    }

    private static final class Request {
        private final List<String> groupIds;
        private final int maxPathsPerGroup;
        private final int maxRipupNets;
        private final int maxNetLoads;
        private final int softContextSegments;
        private final int routeHaloTiles;

        private Request(
            List<String> groupIds,
            int maxPathsPerGroup,
            int maxRipupNets,
            int maxNetLoads,
            int softContextSegments,
            int routeHaloTiles
        ) {
            this.groupIds = groupIds;
            this.maxPathsPerGroup = maxPathsPerGroup;
            this.maxRipupNets = maxRipupNets;
            this.maxNetLoads = maxNetLoads;
            this.softContextSegments = softContextSegments;
            this.routeHaloTiles = routeHaloTiles;
        }

        private static Request from(Map<String, Object> params) {
            int maxPaths = intField(params, "max_paths_per_group", DEFAULT_MAX_PATHS_PER_GROUP);
            int maxRipupNets = intField(params, "max_ripup_nets", DEFAULT_MAX_RIPUP_NETS);
            int maxNetLoads = intField(params, "max_net_loads", DEFAULT_MAX_NET_LOADS);
            int softContextSegments = intField(params, "soft_context_segments", DEFAULT_SOFT_CONTEXT_SEGMENTS);
            int routeHaloTiles = intField(params, "route_halo_tiles", DEFAULT_ROUTE_HALO_TILES);
            if (maxPaths < 1
                || maxRipupNets < 1
                || maxNetLoads < 1
                || softContextSegments < 0
                || routeHaloTiles < 0) {
                throw new IllegalArgumentException("hardblock interface reroute limits are invalid");
            }
            return new Request(
                optionalStringList(params, "group_ids"),
                maxPaths,
                maxRipupNets,
                maxNetLoads,
                softContextSegments,
                routeHaloTiles
            );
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
