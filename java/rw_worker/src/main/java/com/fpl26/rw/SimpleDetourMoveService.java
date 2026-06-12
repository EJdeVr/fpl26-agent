package com.fpl26.rw;

import com.fpl26.rw.edit.EditJson;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.DesignTools;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.SiteTypeEnum;
import com.xilinx.rapidwright.eco.ECOPlacementHelper;
import com.xilinx.rapidwright.edif.EDIFHierCellInst;
import com.xilinx.rapidwright.edif.EDIFHierPortInst;
import com.xilinx.rapidwright.placer.blockplacer.Point;

import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

final class SimpleDetourMoveService {
    private static final int DEFAULT_MAX_PATHS_CONSIDERED = 8;
    private static final int DEFAULT_MAX_CELLS_TO_MOVE = 8;
    private static final int DEFAULT_MAX_IMPACTED_NETS_PER_CELL = 16;
    private static final int DEFAULT_MAX_TOTAL_IMPACTED_NETS = 128;
    private static final int DEFAULT_MAX_NET_LOADS = 128;
    private static final double DEFAULT_SLACK_WINDOW_NS = 0.25;
    private static final double DEFAULT_MIN_DETOUR_RATIO = 2.0;

    private final DcpStore dcpStore;

    SimpleDetourMoveService(DcpStore dcpStore) {
        this.dcpStore = dcpStore;
    }

    String applySimpleDetourMove(String paramsJson) throws IOException {
        Design design = dcpStore.requireCurrentDesign();
        Map<String, Object> params = parseObject(paramsJson, "detour move params");
        Map<String, Object> featureSnapshot = objectField(params, "feature_snapshot");
        String candidateDcpPath = stringField(params, "candidate_dcp_path");
        String requestedGroup = optionalString(params, "target_group_id");
        int maxPaths = intField(params, "max_paths_considered", DEFAULT_MAX_PATHS_CONSIDERED);
        int maxCells = intField(params, "max_cells_to_move", DEFAULT_MAX_CELLS_TO_MOVE);
        int maxImpactedPerCell = intField(
            params,
            "max_impacted_nets_per_cell",
            DEFAULT_MAX_IMPACTED_NETS_PER_CELL
        );
        int maxTotalImpacted = intField(
            params,
            "max_total_impacted_nets",
            DEFAULT_MAX_TOTAL_IMPACTED_NETS
        );
        int maxNetLoads = intField(params, "max_net_loads", DEFAULT_MAX_NET_LOADS);
        double slackWindowNs = doubleField(params, "slack_window_ns", DEFAULT_SLACK_WINDOW_NS);
        double minDetourRatio = doubleField(params, "min_detour_ratio", DEFAULT_MIN_DETOUR_RATIO);
        if (maxPaths < 1 || maxCells < 1 || maxImpactedPerCell < 1 || maxTotalImpacted < 1) {
            throw new IllegalArgumentException("detour move caps must be positive");
        }
        if (slackWindowNs < 0.0 || minDetourRatio <= 0.0) {
            throw new IllegalArgumentException("detour move slack window and detour ratio are invalid");
        }

        Map<String, Object> group = targetGroup(featureSnapshot, requestedGroup);
        String groupId = stringField(group, "candidate_group_id");
        List<Map<String, Object>> paths = mapList(group.get("covered_seed_paths"));
        List<Map<String, Object>> branches = mapList(group.get("route_branches"));
        if (paths.isEmpty() || branches.isEmpty()) {
            throw new IllegalArgumentException("detour move requires covered_seed_paths and route_branches");
        }

        paths.sort(Comparator
            .comparingDouble((Map<String, Object> path) -> numberField(path, "slack_ns", "slack"))
            .thenComparingInt(path -> intField(path, "path_rank", intField(path, "rank", 999999))));
        double worstSlack = numberField(paths.get(0), "slack_ns", "slack");
        Map<String, List<Map<String, Object>>> branchesByNet = branchesByNet(branches);

        LinkedHashMap<String, MovePlan> selected = new LinkedHashMap<>();
        for (Map<String, Object> path : paths) {
            if (selected.size() >= maxCells) {
                break;
            }
            double slack = numberField(path, "slack_ns", "slack");
            if (slack > worstSlack + slackWindowNs) {
                continue;
            }
            if (pathIndex(path) > maxPaths) {
                continue;
            }
            List<String> orderedNets = stringList(path.get("ordered_nets"));
            Set<String> pathPins = new LinkedHashSet<>(stringList(path.get("ordered_pins")));
            Set<String> pathCells = new LinkedHashSet<>(stringList(path.get("ordered_cells")));
            for (String netName : orderedNets) {
                if (selected.size() >= maxCells) {
                    break;
                }
                Map<String, Object> branch = firstMatchingBranch(
                    branchesByNet.get(netName),
                    pathPins,
                    minDetourRatio
                );
                if (branch == null) {
                    continue;
                }
                for (String cellName : adjacentCells(branch)) {
                    if (selected.size() >= maxCells) {
                        break;
                    }
                    if (selected.containsKey(cellName) || !pathCells.contains(cellName)) {
                        continue;
                    }
                    MovePlan plan = buildMovePlan(
                        design,
                        cellName,
                        branch,
                        maxImpactedPerCell,
                        maxNetLoads
                    );
                    if (plan == null) {
                        continue;
                    }
                    selected.put(cellName, plan);
                }
            }
        }
        if (selected.isEmpty()) {
            throw new IllegalArgumentException(
                "simple detour move found no movable cells at min_detour_ratio=" + minDetourRatio
            );
        }

        LinkedHashSet<String> impactedNetNames = new LinkedHashSet<>();
        for (MovePlan plan : selected.values()) {
            for (Net net : plan.impactedNets) {
                impactedNetNames.add(net.getName());
            }
        }
        if (impactedNetNames.size() > maxTotalImpacted) {
            throw new IllegalArgumentException(
                "simple detour move impacted net cap exceeded: " + impactedNetNames.size()
            );
        }

        LinkedHashSet<String> usedTargetSites = new LinkedHashSet<>();
        for (MovePlan plan : selected.values()) {
            usedTargetSites.add(plan.targetSite.getName());
        }
        for (Net net : allImpactedNets(selected.values())) {
            net.unroute();
        }
        for (MovePlan plan : selected.values()) {
            SiteInst sourceSiteInst = plan.cell.getSiteInst();
            if (sourceSiteInst != null) {
                sourceSiteInst.unrouteSite();
            }
            plan.cell.unplace();
            if (sourceSiteInst != null) {
                sourceSiteInst.routeSite();
            }
            if (!design.placeCell(plan.cell, plan.targetSite, plan.targetBel)) {
                throw new IllegalStateException(
                    "RapidWright placement failed for "
                        + plan.cell.getName()
                        + " -> "
                        + plan.targetSite.getName()
                        + "/"
                        + plan.targetBel.getName()
                );
            }
            SiteInst siteInst = plan.cell.getSiteInst();
            if (siteInst != null) {
                siteInst.routeSite();
            }
        }

        DcpStore.CheckpointState candidate = dcpStore.writeCurrent(Path.of(candidateDcpPath));
        List<Map<String, Object>> moved = new ArrayList<>();
        for (MovePlan plan : selected.values()) {
            moved.add(plan.toJsonMap());
        }
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("status", "ok");
        response.put("schema_version", 1);
        response.put("recipe", "simple_detour_move_v1");
        response.put("target_group_id", groupId);
        response.put("min_detour_ratio", minDetourRatio);
        response.put("slack_window_ns", slackWindowNs);
        response.put("max_paths_considered", maxPaths);
        response.put("moved_cells", moved);
        response.put("impacted_nets", new ArrayList<>(impactedNetNames));
        response.put("ripup_nets", new ArrayList<>(impactedNetNames));
        response.put("counts", Map.of(
            "moved_cells", selected.size(),
            "impacted_nets", impactedNetNames.size(),
            "unique_target_sites", usedTargetSites.size()
        ));
        response.put("candidate_checkpoint", parseObject("{" + candidate.toJsonFields() + "}", "candidate"));
        response.put("candidate_dcp_path", candidate.path());
        return EditJson.jsonValue(response, false).substring(1, EditJson.jsonValue(response, false).length() - 1);
    }

    private static Collection<Net> allImpactedNets(Collection<MovePlan> plans) {
        LinkedHashMap<String, Net> nets = new LinkedHashMap<>();
        for (MovePlan plan : plans) {
            for (Net net : plan.impactedNets) {
                nets.putIfAbsent(net.getName(), net);
            }
        }
        return nets.values();
    }

    private static MovePlan buildMovePlan(
        Design design,
        String cellName,
        Map<String, Object> branch,
        int maxImpactedPerCell,
        int maxNetLoads
    ) {
        Cell cell = design.getCell(cellName);
        if (!movableCell(cell)) {
            return null;
        }
        List<Net> impacted = connectedNets(design, cell, maxNetLoads);
        if (impacted.isEmpty() || impacted.size() > maxImpactedPerCell) {
            return null;
        }
        List<Point> points = new ArrayList<>();
        for (Net net : impacted) {
            for (SitePinInst pin : safePins(net)) {
                if (pin.getTile() != null) {
                    points.add(new Point(pin.getTile()));
                }
            }
        }
        if (points.isEmpty()) {
            return null;
        }
        Site sourceSite = cell.getSite();
        BEL sourceBel = cell.getBEL();
        if (sourceSite == null || sourceBel == null) {
            return null;
        }
        Site centroid = ECOPlacementHelper.getCentroidOfPoints(
            design.getDevice(),
            points,
            Set.of(SiteTypeEnum.SLICEL, SiteTypeEnum.SLICEM)
        );
        if (centroid == null) {
            return null;
        }
        Site targetSite = null;
        BEL targetBel = null;
        for (Site candidate : ECOPlacementHelper.spiralOutFrom(centroid)) {
            if (candidate == null || candidate.equals(sourceSite)) {
                continue;
            }
            SiteTypeEnum type = candidate.getSiteTypeEnum();
            if (type != SiteTypeEnum.SLICEL && type != SiteTypeEnum.SLICEM) {
                continue;
            }
            if (design.getSiteInstFromSite(candidate) != null) {
                continue;
            }
            BEL bel = candidate.getBEL(sourceBel.getName());
            if (bel == null) {
                continue;
            }
            targetSite = candidate;
            targetBel = bel;
            break;
        }
        if (targetSite == null || targetBel == null) {
            return null;
        }
        return new MovePlan(cell, sourceSite, sourceBel, targetSite, targetBel, impacted, branch);
    }

    private static boolean movableCell(Cell cell) {
        if (cell == null || !cell.isPlaced() || cell.isCellFixed() || cell.isBELFixed() || cell.isSiteFixed()) {
            return false;
        }
        String type = upper(cell.getType());
        if (!type.contains("LUT")) {
            return false;
        }
        if (type.contains("RAM") || type.contains("SRL")) {
            return false;
        }
        SiteInst siteInst = cell.getSiteInst();
        if (siteInst == null) {
            return false;
        }
        SiteTypeEnum siteType = siteInst.getSiteTypeEnum();
        return siteType == SiteTypeEnum.SLICEL || siteType == SiteTypeEnum.SLICEM;
    }

    private static List<Net> connectedNets(Design design, Cell cell, int maxNetLoads) {
        LinkedHashMap<String, Net> nets = new LinkedHashMap<>();
        EDIFHierCellInst hier = cell.getEDIFHierCellInst();
        if (hier == null) {
            return List.of();
        }
        for (EDIFHierPortInst port : hier.getHierPortInsts()) {
            Net net = null;
            try {
                net = port.getRoutedPhysicalNet(design);
            } catch (RuntimeException ignored) {
                // Try the netlist resolver below.
            }
            if (net == null) {
                try {
                    net = design.getNetlist().getPhysicalNetFromPin(port, design);
                } catch (RuntimeException ignored) {
                    // Ignore unresolved ports.
                }
            }
            if (safeSignalNet(net, maxNetLoads)) {
                nets.putIfAbsent(net.getName(), net);
            }
        }
        return new ArrayList<>(nets.values());
    }

    private static List<SitePinInst> safePins(Net net) {
        List<SitePinInst> pins = new ArrayList<>();
        if (net == null) {
            return pins;
        }
        SitePinInst source = net.getSource();
        if (source != null) {
            pins.add(source);
        }
        for (SitePinInst sink : net.getSinkPins()) {
            if (sink != null) {
                pins.add(sink);
            }
        }
        return pins;
    }

    private static boolean safeSignalNet(Net net, int maxNetLoads) {
        if (net == null || net.isStaticNet() || net.isClockNet()) {
            return false;
        }
        String name = upper(net.getName());
        if (name.contains("CLK") || name.contains("CLOCK") || name.contains("RESET")
            || name.contains("RST") || name.contains("GND") || name.contains("VCC")
            || name.contains("CONST")) {
            return false;
        }
        return net.getSinkPins() != null && net.getSinkPins().size() <= maxNetLoads;
    }

    private static Map<String, List<Map<String, Object>>> branchesByNet(List<Map<String, Object>> branches) {
        Map<String, List<Map<String, Object>>> result = new LinkedHashMap<>();
        for (Map<String, Object> branch : branches) {
            String net = optionalString(branch, "net");
            if (net.isEmpty()) {
                continue;
            }
            result.computeIfAbsent(net, ignored -> new ArrayList<>()).add(branch);
        }
        return result;
    }

    private static Map<String, Object> firstMatchingBranch(
        List<Map<String, Object>> branches,
        Set<String> pathPins,
        double minDetourRatio
    ) {
        if (branches == null) {
            return null;
        }
        for (Map<String, Object> branch : branches) {
            double ratio = numberField(branch, "detour_ratio");
            if (ratio < minDetourRatio) {
                continue;
            }
            String sourcePin = optionalString(branch, "source_pin");
            String sinkPin = optionalString(branch, "sink_pin");
            if ((!sourcePin.isEmpty() && !pathPins.contains(sourcePin))
                || (!sinkPin.isEmpty() && !pathPins.contains(sinkPin))) {
                continue;
            }
            return branch;
        }
        return null;
    }

    private static List<String> adjacentCells(Map<String, Object> branch) {
        LinkedHashSet<String> cells = new LinkedHashSet<>();
        String sourcePin = optionalString(branch, "source_pin");
        String sinkPin = optionalString(branch, "sink_pin");
        String sourceCell = cellNameFromPin(sourcePin);
        String sinkCell = cellNameFromPin(sinkPin);
        if (sourceCell != null) {
            cells.add(sourceCell);
        }
        if (sinkCell != null) {
            cells.add(sinkCell);
        }
        return new ArrayList<>(cells);
    }

    private static String cellNameFromPin(String pinName) {
        if (pinName == null || pinName.isBlank()) {
            return null;
        }
        int slash = pinName.lastIndexOf('/');
        if (slash <= 0) {
            return null;
        }
        return pinName.substring(0, slash);
    }

    private static Map<String, Object> targetGroup(Map<String, Object> featureSnapshot, String requestedGroup) {
        Map<String, Object> snapshot = objectField(featureSnapshot, "candidate_path_group_snapshot");
        String target = requestedGroup.isEmpty()
            ? optionalString(snapshot, "current_most_critical_group_id")
            : requestedGroup;
        List<Map<String, Object>> groups = mapList(snapshot.get("candidate_path_groups"));
        if (target.isEmpty() && !groups.isEmpty()) {
            return groups.get(0);
        }
        for (Map<String, Object> group : groups) {
            if (target.equals(optionalString(group, "candidate_group_id"))) {
                return group;
            }
        }
        throw new IllegalArgumentException("detour move target group not found: " + target);
    }

    private static int pathIndex(Map<String, Object> path) {
        int rank = intField(path, "path_rank", intField(path, "rank", 1));
        return Math.max(1, rank);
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
            throw new IllegalArgumentException("detour move field must be an object: " + key);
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

    private static String stringField(Map<String, Object> values, String key) {
        String value = optionalString(values, key);
        if (value.isEmpty()) {
            throw new IllegalArgumentException("detour move field is required: " + key);
        }
        return value;
    }

    private static String optionalString(Map<String, Object> values, String key) {
        Object value = values.get(key);
        return value instanceof String text ? text : "";
    }

    private static int intField(Map<String, Object> values, String key, int defaultValue) {
        Object value = values.get(key);
        if (value instanceof Number number) {
            return number.intValue();
        }
        return defaultValue;
    }

    private static double doubleField(Map<String, Object> values, String key, double defaultValue) {
        Object value = values.get(key);
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        return defaultValue;
    }

    private static double numberField(Map<String, Object> values, String key) {
        Object value = values.get(key);
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        return 0.0;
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

    private static String upper(String value) {
        return value == null ? "" : value.toUpperCase(Locale.ROOT);
    }

    private static final class MovePlan {
        private final Cell cell;
        private final Site sourceSite;
        private final BEL sourceBel;
        private final Site targetSite;
        private final BEL targetBel;
        private final List<Net> impactedNets;
        private final Map<String, Object> branch;

        private MovePlan(
            Cell cell,
            Site sourceSite,
            BEL sourceBel,
            Site targetSite,
            BEL targetBel,
            List<Net> impactedNets,
            Map<String, Object> branch
        ) {
            this.cell = cell;
            this.sourceSite = sourceSite;
            this.sourceBel = sourceBel;
            this.targetSite = targetSite;
            this.targetBel = targetBel;
            this.impactedNets = impactedNets;
            this.branch = branch;
        }

        private Map<String, Object> toJsonMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("cell", cell.getName());
            values.put("cell_type", cell.getType());
            values.put("from_site", sourceSite.getName());
            values.put("from_bel", sourceBel.getName());
            values.put("to_site", targetSite.getName());
            values.put("to_bel", targetBel.getName());
            values.put("detour_net", optionalString(branch, "net"));
            values.put("detour_ratio", numberField(branch, "detour_ratio"));
            values.put("source_pin", optionalString(branch, "source_pin"));
            values.put("sink_pin", optionalString(branch, "sink_pin"));
            List<String> nets = new ArrayList<>();
            for (Net net : impactedNets) {
                nets.add(net.getName());
            }
            values.put("impacted_nets", nets);
            return values;
        }
    }
}
