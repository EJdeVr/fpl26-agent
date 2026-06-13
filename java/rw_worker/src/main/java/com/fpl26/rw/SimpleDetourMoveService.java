package com.fpl26.rw;

import com.fpl26.rw.edit.EditJson;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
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
    private static final int DEFAULT_V2_RADIUS_TILES = 10;
    private static final double DEFAULT_V2_CRITICAL_WEIGHT = 4.0;
    private static final double DEFAULT_V2_INCIDENT_WEIGHT = 1.0;
    private static final double DEFAULT_V2_STRETCH_WEIGHT = 3.0;
    private static final double DEFAULT_V2_MOVE_WEIGHT = 4.5;
    private static final double DEFAULT_V2_MAX_SINGLE_NET_GROWTH_TILES = 8.0;
    private static final double DEFAULT_V2_MAX_TOTAL_INCIDENT_GROWTH_RATIO = 0.75;

    private final DcpStore dcpStore;

    SimpleDetourMoveService(DcpStore dcpStore) {
        this.dcpStore = dcpStore;
    }

    String applySimpleDetourMove(String paramsJson) throws IOException {
        return applyDetourMove(paramsJson, false);
    }

    String applySimpleDetourMoveV2(String paramsJson) throws IOException {
        return applyDetourMove(paramsJson, true);
    }

    private String applyDetourMove(String paramsJson, boolean useV2Targeting) throws IOException {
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
        V2Params v2Params = V2Params.from(params);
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
                        maxNetLoads,
                        useV2Targeting,
                        v2Params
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
                try {
                    sourceSiteInst.routeSite();
                } catch (RuntimeException exc) {
                    throw new IllegalArgumentException(
                        "simple detour move rejected target "
                            + plan.targetSite.getName()
                            + ": source site could not be restored after unplace: "
                            + exc.getMessage(),
                        exc
                    );
                }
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
                try {
                    siteInst.routeSite();
                } catch (RuntimeException exc) {
                    throw new IllegalArgumentException(
                        "simple detour move rejected target "
                            + plan.targetSite.getName()
                            + ": target site local routing failed: "
                            + exc.getMessage(),
                        exc
                    );
                }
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
        response.put("recipe", useV2Targeting ? "simple_detour_move_v2" : "simple_detour_move_v1");
        response.put("target_group_id", groupId);
        response.put("min_detour_ratio", minDetourRatio);
        response.put("slack_window_ns", slackWindowNs);
        response.put("max_paths_considered", maxPaths);
        if (useV2Targeting) {
            response.put("v2_params", v2Params.toJsonMap());
        }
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
        String json = EditJson.jsonValue(response, false);
        return json.substring(1, json.length() - 1);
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
        int maxNetLoads,
        boolean useV2Targeting,
        V2Params v2Params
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
        if (useV2Targeting) {
            return buildMovePlanV2(
                design,
                cell,
                sourceSite,
                sourceBel,
                impacted,
                branch,
                v2Params
            );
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

    private static MovePlan buildMovePlanV2(
        Design design,
        Cell cell,
        Site sourceSite,
        BEL sourceBel,
        List<Net> impacted,
        Map<String, Object> branch,
        V2Params params
    ) {
        Site counterpartSite = criticalCounterpartSite(design, cell.getName(), branch);
        if (counterpartSite == null || counterpartSite.getTile() == null || sourceSite.getTile() == null) {
            return null;
        }
        List<IncidentProfile> incidentProfiles = incidentProfiles(impacted, sourceSite);
        double oldCriticalDistance = tileDistance(sourceSite, counterpartSite);
        double oldIncidentTotal = 0.0;
        for (IncidentProfile profile : incidentProfiles) {
            oldIncidentTotal += profile.oldDistance;
        }

        MovePlan best = null;
        double bestScore = Double.NEGATIVE_INFINITY;
        for (Site candidate : ECOPlacementHelper.spiralOutFrom(sourceSite)) {
            if (candidate == null || candidate.equals(sourceSite) || candidate.getTile() == null) {
                continue;
            }
            double moveDistance = tileDistance(sourceSite, candidate);
            if (moveDistance > params.radiusTiles) {
                continue;
            }
            SiteTypeEnum type = candidate.getSiteTypeEnum();
            if (type != SiteTypeEnum.SLICEL && type != SiteTypeEnum.SLICEM) {
                continue;
            }
            if (design.getSiteInstFromSite(candidate) != null) {
                continue;
            }
            BEL candidateBel = candidate.getBEL(sourceBel.getName());
            if (candidateBel == null) {
                continue;
            }
            double newCriticalDistance = tileDistance(candidate, counterpartSite);
            double criticalGain = oldCriticalDistance - newCriticalDistance;
            if (criticalGain <= 0.0) {
                continue;
            }
            double newIncidentTotal = 0.0;
            double stretchPenalty = 0.0;
            boolean rejected = false;
            for (IncidentProfile profile : incidentProfiles) {
                double newDistance = profile.distanceTo(candidate);
                newIncidentTotal += newDistance;
                double growth = newDistance - profile.oldDistance;
                if (growth > params.maxSingleNetGrowthTiles) {
                    rejected = true;
                    break;
                }
                double excess = Math.max(0.0, growth - params.allowedGrowthTiles);
                stretchPenalty += excess * excess;
            }
            if (rejected) {
                continue;
            }
            double incidentGrowth = newIncidentTotal - oldIncidentTotal;
            if (incidentGrowth > criticalGain * params.maxTotalIncidentGrowthRatio) {
                continue;
            }
            double score =
                params.criticalWeight * criticalGain
                    - params.incidentWeight * Math.max(0.0, incidentGrowth)
                    - params.stretchWeight * stretchPenalty
                    - params.moveWeight * moveDistance;
            if (best == null || score > bestScore) {
                bestScore = score;
                best = new MovePlan(
                    cell,
                    sourceSite,
                    sourceBel,
                    candidate,
                    candidateBel,
                    impacted,
                    branch,
                    score,
                    criticalGain,
                    incidentGrowth,
                    moveDistance,
                    stretchPenalty,
                    oldCriticalDistance,
                    newCriticalDistance
                );
            }
        }
        return best;
    }

    private static Site criticalCounterpartSite(Design design, String movedCellName, Map<String, Object> branch) {
        String sourceCell = cellNameFromPin(optionalString(branch, "source_pin"));
        String sinkCell = cellNameFromPin(optionalString(branch, "sink_pin"));
        String counterpartCell = movedCellName.equals(sourceCell) ? sinkCell : sourceCell;
        if (counterpartCell == null || counterpartCell.isEmpty() || counterpartCell.equals(movedCellName)) {
            return null;
        }
        Cell cell = design.getCell(counterpartCell);
        return cell == null ? null : cell.getSite();
    }

    private static List<IncidentProfile> incidentProfiles(List<Net> nets, Site movedSite) {
        List<IncidentProfile> profiles = new ArrayList<>();
        for (Net net : nets) {
            List<SitePinInst> pins = safePins(net);
            double x = 0.0;
            double y = 0.0;
            int count = 0;
            for (SitePinInst pin : pins) {
                if (pin == null || pin.getTile() == null || pin.getSiteInst() == null) {
                    continue;
                }
                Site site = pin.getSiteInst().getSite();
                if (site != null && site.equals(movedSite)) {
                    continue;
                }
                x += pin.getTile().getColumn();
                y += pin.getTile().getRow();
                count++;
            }
            if (count == 0) {
                continue;
            }
            double cx = x / count;
            double cy = y / count;
            profiles.add(new IncidentProfile(net.getName(), cx, cy, pointDistance(movedSite, cx, cy)));
        }
        return profiles;
    }

    private static double tileDistance(Site a, Site b) {
        if (a == null || b == null || a.getTile() == null || b.getTile() == null) {
            return Double.POSITIVE_INFINITY;
        }
        return Math.abs(a.getTile().getColumn() - b.getTile().getColumn())
            + Math.abs(a.getTile().getRow() - b.getTile().getRow());
    }

    private static double pointDistance(Site site, double x, double y) {
        if (site == null || site.getTile() == null) {
            return Double.POSITIVE_INFINITY;
        }
        return Math.abs(site.getTile().getColumn() - x) + Math.abs(site.getTile().getRow() - y);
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
        private final double score;
        private final double criticalGain;
        private final double incidentGrowth;
        private final double moveDistance;
        private final double stretchPenalty;
        private final double oldCriticalDistance;
        private final double newCriticalDistance;

        private MovePlan(
            Cell cell,
            Site sourceSite,
            BEL sourceBel,
            Site targetSite,
            BEL targetBel,
            List<Net> impactedNets,
            Map<String, Object> branch
        ) {
            this(
                cell,
                sourceSite,
                sourceBel,
                targetSite,
                targetBel,
                impactedNets,
                branch,
                Double.NaN,
                Double.NaN,
                Double.NaN,
                Double.NaN,
                Double.NaN,
                Double.NaN,
                Double.NaN
            );
        }

        private MovePlan(
            Cell cell,
            Site sourceSite,
            BEL sourceBel,
            Site targetSite,
            BEL targetBel,
            List<Net> impactedNets,
            Map<String, Object> branch,
            double score,
            double criticalGain,
            double incidentGrowth,
            double moveDistance,
            double stretchPenalty,
            double oldCriticalDistance,
            double newCriticalDistance
        ) {
            this.cell = cell;
            this.sourceSite = sourceSite;
            this.sourceBel = sourceBel;
            this.targetSite = targetSite;
            this.targetBel = targetBel;
            this.impactedNets = impactedNets;
            this.branch = branch;
            this.score = score;
            this.criticalGain = criticalGain;
            this.incidentGrowth = incidentGrowth;
            this.moveDistance = moveDistance;
            this.stretchPenalty = stretchPenalty;
            this.oldCriticalDistance = oldCriticalDistance;
            this.newCriticalDistance = newCriticalDistance;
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
            if (!Double.isNaN(score)) {
                values.put("v2_score", score);
                values.put("v2_critical_gain_tiles", criticalGain);
                values.put("v2_incident_growth_tiles", incidentGrowth);
                values.put("v2_move_distance_tiles", moveDistance);
                values.put("v2_stretch_penalty", stretchPenalty);
                values.put("v2_old_critical_distance_tiles", oldCriticalDistance);
                values.put("v2_new_critical_distance_tiles", newCriticalDistance);
            }
            List<String> nets = new ArrayList<>();
            for (Net net : impactedNets) {
                nets.add(net.getName());
            }
            values.put("impacted_nets", nets);
            return values;
        }
    }

    private static final class IncidentProfile {
        private final String netName;
        private final double centroidX;
        private final double centroidY;
        private final double oldDistance;

        private IncidentProfile(String netName, double centroidX, double centroidY, double oldDistance) {
            this.netName = netName;
            this.centroidX = centroidX;
            this.centroidY = centroidY;
            this.oldDistance = oldDistance;
        }

        private double distanceTo(Site site) {
            return pointDistance(site, centroidX, centroidY);
        }
    }

    private static final class V2Params {
        private final int radiusTiles;
        private final double criticalWeight;
        private final double incidentWeight;
        private final double stretchWeight;
        private final double moveWeight;
        private final double maxSingleNetGrowthTiles;
        private final double maxTotalIncidentGrowthRatio;
        private final double allowedGrowthTiles;

        private V2Params(
            int radiusTiles,
            double criticalWeight,
            double incidentWeight,
            double stretchWeight,
            double moveWeight,
            double maxSingleNetGrowthTiles,
            double maxTotalIncidentGrowthRatio,
            double allowedGrowthTiles
        ) {
            this.radiusTiles = radiusTiles;
            this.criticalWeight = criticalWeight;
            this.incidentWeight = incidentWeight;
            this.stretchWeight = stretchWeight;
            this.moveWeight = moveWeight;
            this.maxSingleNetGrowthTiles = maxSingleNetGrowthTiles;
            this.maxTotalIncidentGrowthRatio = maxTotalIncidentGrowthRatio;
            this.allowedGrowthTiles = allowedGrowthTiles;
        }

        private static V2Params from(Map<String, Object> params) {
            double maxSingle = doubleField(
                params,
                "v2_max_single_net_growth_tiles",
                DEFAULT_V2_MAX_SINGLE_NET_GROWTH_TILES
            );
            return new V2Params(
                intField(params, "v2_radius_tiles", DEFAULT_V2_RADIUS_TILES),
                doubleField(params, "v2_critical_weight", DEFAULT_V2_CRITICAL_WEIGHT),
                doubleField(params, "v2_incident_weight", DEFAULT_V2_INCIDENT_WEIGHT),
                doubleField(params, "v2_stretch_weight", DEFAULT_V2_STRETCH_WEIGHT),
                doubleField(params, "v2_move_weight", DEFAULT_V2_MOVE_WEIGHT),
                maxSingle,
                doubleField(
                    params,
                    "v2_max_total_incident_growth_ratio",
                    DEFAULT_V2_MAX_TOTAL_INCIDENT_GROWTH_RATIO
                ),
                doubleField(params, "v2_allowed_growth_tiles", maxSingle)
            );
        }

        private Map<String, Object> toJsonMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("radius_tiles", radiusTiles);
            values.put("critical_weight", criticalWeight);
            values.put("incident_weight", incidentWeight);
            values.put("stretch_weight", stretchWeight);
            values.put("move_weight", moveWeight);
            values.put("max_single_net_growth_tiles", maxSingleNetGrowthTiles);
            values.put("max_total_incident_growth_ratio", maxTotalIncidentGrowthRatio);
            values.put("allowed_growth_tiles", allowedGrowthTiles);
            return values;
        }
    }
}
