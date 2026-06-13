package com.fpl26.rw;

import com.fpl26.rw.edit.EditJson;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.Tile;
import com.xilinx.rapidwright.eco.FanOutOptimization;
import com.xilinx.rapidwright.edif.EDIFHierNet;
import com.xilinx.rapidwright.edif.EDIFHierPortInst;
import com.xilinx.rapidwright.edif.EDIFNetlist;

import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

final class HardblockInterfaceCloneService {
    private static final int DEFAULT_MIN_FANOUT = 2;
    private static final int DEFAULT_MAX_FANOUT = 512;
    private static final double DEFAULT_SLACK_WINDOW_NS = 0.25;
    private static final int DEFAULT_MAX_PATHS_PER_GROUP = 8;
    private static final int DEFAULT_MAX_CANDIDATES_PER_GROUP = 4;
    private static final String FAMILY_INPUT_DRIVER = "hardblock_input_driver";
    private static final String SCOPE_RW_AUTO = "rw_auto_split_hardblock_interface_net";

    private final DcpStore dcpStore;

    HardblockInterfaceCloneService(DcpStore dcpStore) {
        this.dcpStore = dcpStore;
    }

    String hardblockLutFfCloneOpportunities(String paramsJson) {
        Design design = dcpStore.requireCurrentDesign();
        Map<String, Object> params = parseObject(paramsJson, "hardblock LUT/FF clone opportunity params");
        Request request = Request.from(params);
        List<CloneCandidate> candidates = buildCandidates(design, objectField(params, "feature_snapshot"), request);
        List<Map<String, Object>> candidateJson = new ArrayList<>();
        for (CloneCandidate candidate : candidates) {
            candidateJson.add(candidate.toJsonMap());
        }
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("group_ids", request.groupIds);
        response.put("families", request.families);
        response.put("max_candidates_per_group", request.maxCandidatesPerGroup);
        response.put("candidates", candidateJson);
        if (candidateJson.isEmpty()) {
            response.put("not_applicable_summary", Map.of(
                "message",
                "no hardblock LUT/FF clone candidates matched the requested groups"
            ));
        }
        return unwrap(EditJson.jsonValue(response, false));
    }

    String applyHardblockLutFfClone(String paramsJson) throws IOException {
        Design design = dcpStore.requireCurrentDesign();
        Map<String, Object> params = parseObject(paramsJson, "hardblock LUT/FF clone apply params");
        Request request = Request.from(params);
        String candidateDcpPath = stringField(params, "candidate_dcp_path");
        boolean onlyUseEmptySites = booleanField(params, "only_use_empty_sites", true);
        List<Map<String, Object>> selectedClones = mapList(params.get("selected_clones"));
        if (selectedClones.isEmpty()) {
            throw new IllegalArgumentException("hardblock LUT/FF clone apply requires selected_clones");
        }

        List<CloneCandidate> candidates = buildCandidates(design, objectField(params, "feature_snapshot"), request);
        Map<String, CloneCandidate> byId = new LinkedHashMap<>();
        for (CloneCandidate candidate : candidates) {
            byId.put(candidate.candidateId, candidate);
        }

        LinkedHashMap<String, AppliedClone> selected = new LinkedHashMap<>();
        for (Map<String, Object> selection : selectedClones) {
            String candidateId = stringField(selection, "candidate_id");
            String cloneScope = stringField(selection, "clone_scope");
            if (!SCOPE_RW_AUTO.equals(cloneScope)) {
                throw new IllegalArgumentException("unsupported hardblock clone_scope: " + cloneScope);
            }
            CloneCandidate candidate = byId.get(candidateId);
            if (candidate == null) {
                throw new IllegalArgumentException("selected hardblock clone candidate_id not available: " + candidateId);
            }
            if (selected.containsKey(candidate.netName)) {
                throw new IllegalArgumentException("selected hardblock clones include duplicate net");
            }
            selected.put(candidate.netName, new AppliedClone(candidate, cloneScope));
        }

        Set<String> beforeCells = cellNameSet(design);
        Set<String> beforeNets = netNameSet(design);
        for (AppliedClone clone : selected.values()) {
            Net net = design.getNet(clone.candidate.netName);
            if (net == null) {
                throw new IllegalStateException("selected hardblock interface net disappeared: " + clone.candidate.netName);
            }
            try {
                FanOutOptimization.cutFanOutOfRoutedNet(design, net, 2, onlyUseEmptySites);
            } catch (RuntimeException exc) {
                throw new IllegalStateException(
                    "hardblock LUT/FF clone failed for candidate "
                        + clone.candidate.candidateId
                        + " net="
                        + clone.candidate.netName
                        + " fanout="
                        + clone.candidate.fanout
                        + ": "
                        + exc.getMessage(),
                    exc
                );
            }
        }

        LinkedHashSet<String> newCells = newNames(cellNameSet(design), beforeCells);
        LinkedHashSet<String> newNets = newNames(netNameSet(design), beforeNets);
        LinkedHashSet<String> repairNets = new LinkedHashSet<>(selected.keySet());
        repairNets.addAll(newNets);

        DcpStore.CheckpointState candidate = dcpStore.writeCurrent(Path.of(candidateDcpPath));
        List<Map<String, Object>> applied = new ArrayList<>();
        for (AppliedClone clone : selected.values()) {
            applied.add(clone.toJsonMap());
        }
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("status", "ok");
        response.put("recipe", "hardblock_lut_ff_clone_llm_v1");
        response.put("only_use_empty_sites", onlyUseEmptySites);
        response.put("selected_clones", applied);
        response.put("changed_objects", Map.of(
            "net_names", new ArrayList<>(repairNets),
            "replica_net_names", new ArrayList<>(newNets),
            "replica_cell_names", new ArrayList<>(newCells),
            "changed_object_discovery", "new_cell_and_net_name_diff"
        ));
        response.put("repair_scope", Map.of(
            "mode", "route_design_default",
            "net_names", new ArrayList<>(repairNets)
        ));
        response.put("counts", Map.of(
            "selected_clones", selected.size(),
            "replica_net_names", newNets.size(),
            "replica_cell_names", newCells.size(),
            "repair_nets", repairNets.size()
        ));
        response.put("candidate_checkpoint", parseObject("{" + candidate.toJsonFields() + "}", "candidate"));
        response.put("candidate_dcp_path", candidate.path());
        return unwrap(EditJson.jsonValue(response, false));
    }

    private static List<CloneCandidate> buildCandidates(
        Design design,
        Map<String, Object> featureSnapshot,
        Request request
    ) {
        List<Map<String, Object>> groups = requestedGroups(featureSnapshot, request.groupIds);
        List<CloneCandidate> result = new ArrayList<>();
        for (int groupIndex = 0; groupIndex < groups.size(); groupIndex++) {
            Map<String, Object> group = groups.get(groupIndex);
            String groupId = stringField(group, "candidate_group_id");
            if (!groupTouchesHardblock(group) || !request.families.contains(FAMILY_INPUT_DRIVER)) {
                continue;
            }
            List<NetContext> contexts = netContextsForGroup(design, group, request);
            List<CloneCandidate> groupCandidates = new ArrayList<>();
            for (NetContext context : contexts) {
                SoftDriver driver = selectableSoftDriverNet(
                    context.net,
                    request.minFanout,
                    request.maxFanout,
                    request.allowControlNets
                );
                if (driver == null || !netTouchesHardblock(context.net)) {
                    continue;
                }
                groupCandidates.add(new CloneCandidate(
                    "",
                    groupId,
                    FAMILY_INPUT_DRIVER,
                    context.net,
                    driver,
                    context,
                    hardblockInfo(context.net),
                    interfaceNetInfo(context.net, context.criticalSinkPins),
                    geometryInfo(context.net, driver.cell)
                ));
            }
            groupCandidates.sort(CloneCandidate::compareForMenu);
            int count = Math.min(request.maxCandidatesPerGroup, groupCandidates.size());
            for (int index = 0; index < count; index++) {
                CloneCandidate candidate = groupCandidates.get(index).withCandidateId("hb_" + groupIndex + "_" + index);
                result.add(candidate);
            }
        }
        return result;
    }

    private static List<NetContext> netContextsForGroup(
        Design design,
        Map<String, Object> group,
        Request request
    ) {
        List<Map<String, Object>> paths = mapList(group.get("covered_seed_paths"));
        paths.sort(Comparator
            .comparingDouble((Map<String, Object> path) -> numberField(path, "slack_ns", "slack"))
            .thenComparingInt(HardblockInterfaceCloneService::pathRank));
        if (paths.isEmpty()) {
            return List.of();
        }
        double worstSlack = numberField(paths.get(0), "slack_ns", "slack");
        double slackLimit = worstSlack + request.slackWindowNs;
        Map<String, MutableNetContext> byNet = new LinkedHashMap<>();
        for (Map<String, Object> path : paths) {
            int rank = pathRank(path);
            double slack = numberField(path, "slack_ns", "slack");
            if (rank > request.maxPathsPerGroup || slack > slackLimit || !pathTouchesHardblock(design, path)) {
                continue;
            }
            List<String> orderedNets = stringList(path.get("ordered_nets"));
            List<String> sourcePins = stringList(path.get("net_source_pins"));
            List<String> sinkPins = stringList(path.get("net_sink_pins"));
            for (int index = 0; index < orderedNets.size(); index++) {
                Net net = resolvePathNet(
                    design,
                    orderedNets.get(index),
                    indexedString(sourcePins, index),
                    indexedString(sinkPins, index)
                );
                if (net == null || net.getName() == null || net.getName().isBlank()) {
                    continue;
                }
                MutableNetContext context = byNet.computeIfAbsent(net.getName(), key -> new MutableNetContext(net));
                context.record(rank, slack, indexedString(sinkPins, index));
            }
        }
        List<NetContext> result = new ArrayList<>();
        for (MutableNetContext value : byNet.values()) {
            result.add(value.toContext());
        }
        return result;
    }

    private static boolean groupTouchesHardblock(Map<String, Object> group) {
        return hardblockCount(objectFieldOrEmpty(group, "worst_path_structure")) > 0;
    }

    private static int hardblockCount(Map<String, Object> structure) {
        Map<String, Object> counts = objectFieldOrEmpty(structure, "hard_block_counts_on_path");
        return intField(counts, "uram", 0) + intField(counts, "bram", 0) + intField(counts, "dsp", 0);
    }

    private static boolean pathTouchesHardblock(Design design, Map<String, Object> path) {
        for (String cellName : stringList(path.get("ordered_cells"))) {
            Cell cell = design.getCell(cellName);
            if (isHardblockCell(cell)) {
                return true;
            }
        }
        return false;
    }

    private static SoftDriver selectableSoftDriverNet(
        Net net,
        int minFanout,
        int maxFanout,
        boolean allowControlNets
    ) {
        if (net == null || net.isStaticNet() || net.isClockNet()) {
            return null;
        }
        String name = upper(net.getName());
        if (name.contains("CLK") || name.contains("CLOCK") || name.contains("RESET")
            || name.contains("RST") || name.contains("GND") || name.contains("VCC")
            || name.contains("CONST") || name.contains("DEBUG") || name.contains("ILA")) {
            return null;
        }
        if (!allowControlNets && (
            name.contains("CE") || name.contains("EN") || name.contains("WE")
                || name.contains("VALID") || name.contains("READY")
        )) {
            return null;
        }
        if (net.getPIPs() == null || net.getPIPs().isEmpty()) {
            return null;
        }
        int fanout = Math.max(0, net.getFanOut());
        if (fanout < minFanout || fanout > maxFanout) {
            return null;
        }
        Cell driver = fanoutOptimizationDriver(net);
        if (driver == null || driver.getBEL() == null || isHardblockCell(driver)) {
            return null;
        }
        if (unsafeSoftCell(driver)) {
            return null;
        }
        String driverKind = driver.getBEL().isFF() ? "FF" : driver.getBEL().isLUT() ? "LUT" : "";
        if (driverKind.isEmpty()) {
            return null;
        }
        return new SoftDriver(driver, driverKind.toLowerCase(Locale.ROOT));
    }

    private static boolean netTouchesHardblock(Net net) {
        if (net == null) {
            return false;
        }
        SitePinInst source = net.getSource();
        if (sitePinTouchesHardblock(source)) {
            return true;
        }
        if (net.getSinkPins() != null) {
            for (SitePinInst sink : net.getSinkPins()) {
                if (sitePinTouchesHardblock(sink)) {
                    return true;
                }
            }
        }
        return false;
    }

    private static boolean sitePinTouchesHardblock(SitePinInst pin) {
        if (pin == null || pin.getSiteInst() == null || pin.getSiteInst().getSite() == null) {
            return false;
        }
        String siteType = upper(pin.getSiteInst().getSite().getSiteTypeEnum().name());
        return siteType.contains("URAM") || siteType.contains("RAMB") || siteType.contains("BRAM") || siteType.contains("DSP");
    }

    private static boolean isHardblockCell(Cell cell) {
        if (cell == null) {
            return false;
        }
        String type = upper(cell.getType());
        if (type.contains("URAM") || type.contains("RAMB") || type.contains("BRAM") || type.contains("DSP")) {
            return true;
        }
        if (cell.getSite() == null || cell.getSite().getSiteTypeEnum() == null) {
            return false;
        }
        String siteType = upper(cell.getSite().getSiteTypeEnum().name());
        return siteType.contains("URAM") || siteType.contains("RAMB") || siteType.contains("BRAM") || siteType.contains("DSP");
    }

    private static boolean unsafeSoftCell(Cell cell) {
        String type = upper(cell.getType());
        String name = cell.getName() == null ? "" : cell.getName().toLowerCase(Locale.ROOT);
        if (name.contains("ila") || name.contains("debug")) {
            return true;
        }
        return type.contains("RAM")
            || type.contains("SRL")
            || type.contains("CARRY")
            || type.contains("MUXF")
            || type.contains("DSP")
            || type.contains("URAM")
            || type.contains("RAMB")
            || type.contains("BRAM")
            || type.contains("BUFG")
            || type.contains("BUFH")
            || type.contains("BUFR")
            || type.contains("MMCM")
            || type.contains("PLL")
            || type.contains("IBUF")
            || type.contains("OBUF")
            || type.contains("IOBUF")
            || type.contains("GT")
            || type.contains("PCIE");
    }

    private static Cell fanoutOptimizationDriver(Net net) {
        EDIFHierNet hierNet = net.getLogicalHierNet();
        if (hierNet == null || hierNet.getNet() == null) {
            return null;
        }
        List<EDIFHierPortInst> ports;
        try {
            ports = hierNet.getLeafHierPortInsts();
        } catch (RuntimeException exc) {
            return null;
        }
        EDIFHierPortInst output = null;
        for (EDIFHierPortInst port : ports) {
            if (port != null && port.isOutput()) {
                output = port;
                break;
            }
        }
        if (output == null) {
            return null;
        }
        try {
            Cell driver = output.getPhysicalCell(net.getDesign());
            if (driver == null || driver.getBEL() == null || driver.getSiteInst() == null
                || driver.getEDIFCellInst() == null) {
                return null;
            }
            return driver;
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static LinkedHashSet<String> cellNameSet(Design design) {
        LinkedHashSet<String> names = new LinkedHashSet<>();
        for (Cell cell : design.getCells()) {
            if (cell.getName() != null && !cell.getName().isEmpty()) {
                names.add(cell.getName());
            }
        }
        return names;
    }

    private static LinkedHashSet<String> netNameSet(Design design) {
        LinkedHashSet<String> names = new LinkedHashSet<>();
        for (Net net : design.getNets()) {
            if (net.getName() != null && !net.getName().isEmpty()) {
                names.add(net.getName());
            }
        }
        return names;
    }

    private static LinkedHashSet<String> newNames(Set<String> after, Set<String> before) {
        LinkedHashSet<String> result = new LinkedHashSet<>();
        for (String name : after) {
            if (!before.contains(name)) {
                result.add(name);
            }
        }
        return result;
    }

    private static List<Map<String, Object>> requestedGroups(Map<String, Object> featureSnapshot, List<String> requestedGroups) {
        Map<String, Object> snapshot = objectField(featureSnapshot, "candidate_path_group_snapshot");
        List<Map<String, Object>> groups = mapList(snapshot.get("candidate_path_groups"));
        if (requestedGroups.isEmpty()) {
            String mostCritical = optionalString(snapshot, "current_most_critical_group_id");
            if (!mostCritical.isEmpty()) {
                requestedGroups = List.of(mostCritical);
            } else if (!groups.isEmpty()) {
                return List.of(groups.get(0));
            }
        }
        List<Map<String, Object>> result = new ArrayList<>();
        for (String groupId : requestedGroups) {
            for (Map<String, Object> group : groups) {
                if (groupId.equals(optionalString(group, "candidate_group_id"))) {
                    result.add(group);
                    break;
                }
            }
        }
        return result;
    }

    private static Net resolvePathNet(
        Design design,
        String timingNetName,
        String sourcePinName,
        String sinkPinName
    ) {
        Net direct = timingNetName == null ? null : design.getNet(timingNetName);
        if (isResolvedPhysicalNet(direct)) {
            return direct;
        }
        Net sourceNet = physicalNetFromVivadoPin(design, sourcePinName);
        Net sinkNet = physicalNetFromVivadoPin(design, sinkPinName);
        if (sourceNet != null && sourceNet.equals(sinkNet)) {
            return sourceNet;
        }
        if (isResolvedPhysicalNet(sourceNet)) {
            return sourceNet;
        }
        if (isResolvedPhysicalNet(sinkNet)) {
            return sinkNet;
        }
        return sourceNet != null ? sourceNet : sinkNet != null ? sinkNet : direct;
    }

    private static boolean isResolvedPhysicalNet(Net net) {
        return net != null
            && net.getPIPs() != null
            && !net.getPIPs().isEmpty()
            && net.getPins() != null
            && !net.getPins().isEmpty();
    }

    private static Net physicalNetFromVivadoPin(Design design, String pinName) {
        if (pinName == null || pinName.isBlank() || design.getNetlist() == null) {
            return null;
        }
        EDIFNetlist netlist = design.getNetlist();
        EDIFHierPortInst port;
        try {
            port = netlist.getHierPortInstFromName(pinName);
        } catch (RuntimeException ignored) {
            return null;
        }
        if (port == null) {
            return null;
        }
        try {
            return netlist.getPhysicalNetFromPin(port, design);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static String indexedString(List<String> values, int index) {
        if (index < 0 || index >= values.size()) {
            return "";
        }
        String value = values.get(index);
        return value == null ? "" : value;
    }

    private static int pathRank(Map<String, Object> path) {
        return intField(path, "path_rank", intField(path, "rank", 999999));
    }

    private static Map<String, Object> hardblockInfo(Net net) {
        for (SitePinInst pin : safePins(net)) {
            if (sitePinTouchesHardblock(pin)) {
                Site site = pin.getSiteInst() == null ? null : pin.getSiteInst().getSite();
                return Map.of(
                    "kind", hardblockKind(pin),
                    "pin_role", hardblockPinRole(pin),
                    "xy", xy(site)
                );
            }
        }
        return Map.of("kind", "unknown", "pin_role", "unknown", "xy", List.of());
    }

    private static String hardblockKind(SitePinInst pin) {
        String type = pin == null || pin.getSiteInst() == null ? "" : upper(pin.getSiteInst().getSiteTypeEnum().name());
        if (type.contains("URAM")) {
            return "URAM";
        }
        if (type.contains("RAMB") || type.contains("BRAM")) {
            return "BRAM";
        }
        if (type.contains("DSP")) {
            return "DSP";
        }
        return "unknown";
    }

    private static String hardblockPinRole(SitePinInst pin) {
        String name = pin == null ? "" : upper(pin.getName());
        if (name.contains("ADDR") || name.contains("ADR")) {
            return "address";
        }
        if (name.contains("DATA") || name.matches(".*(^|/)D[IOP]?[A-Z0-9_]*$")) {
            return "data";
        }
        if (name.contains("CLK") || name.contains("RST") || name.contains("RESET")
            || name.contains("CE") || name.contains("EN") || name.contains("WE")) {
            return "control";
        }
        return "unknown";
    }

    private static Map<String, Object> interfaceNetInfo(Net net, Set<String> criticalSinkPins) {
        LinkedHashSet<Tile> routeTiles = new LinkedHashSet<>();
        if (net.getPIPs() != null) {
            for (PIP pip : net.getPIPs()) {
                if (pip != null && pip.getTile() != null) {
                    routeTiles.add(pip.getTile());
                }
            }
        }
        List<Point> sinks = new ArrayList<>();
        for (SitePinInst pin : safeSinkPins(net)) {
            if (pin.getTile() != null) {
                sinks.add(new Point(pin.getTile().getColumn(), pin.getTile().getRow()));
            }
        }
        return Map.of(
            "fanout", Math.max(0, net.getFanOut()),
            "critical_sink_count", criticalSinkPins.size(),
            "route_tile_count", routeTiles.size(),
            "routed_length_tiles", routeLengthTiles(routeTiles),
            "load_bbox_tiles", bboxJson(sinks)
        );
    }

    private static Map<String, Object> geometryInfo(Net net, Cell softCell) {
        Point soft = point(softCell == null ? null : softCell.getSite());
        Point hard = null;
        for (SitePinInst pin : safePins(net)) {
            if (sitePinTouchesHardblock(pin)) {
                hard = point(pin.getSiteInst() == null ? null : pin.getSiteInst().getSite());
                break;
            }
        }
        int direct = soft == null || hard == null ? 0 : manhattan(soft, hard);
        int routed = routeLengthTiles(net.getPIPs() == null ? Set.of() : routeTileSet(net));
        double detour = direct <= 0 ? 0.0 : (double) routed / (double) direct;
        return Map.of(
            "soft_to_hardblock_tiles", direct,
            "route_detour_ratio", detour
        );
    }

    private static Set<Tile> routeTileSet(Net net) {
        LinkedHashSet<Tile> result = new LinkedHashSet<>();
        if (net.getPIPs() != null) {
            for (PIP pip : net.getPIPs()) {
                if (pip != null && pip.getTile() != null) {
                    result.add(pip.getTile());
                }
            }
        }
        return result;
    }

    private static int routeLengthTiles(Set<Tile> tiles) {
        if (tiles.isEmpty()) {
            return 0;
        }
        int minX = Integer.MAX_VALUE;
        int maxX = Integer.MIN_VALUE;
        int minY = Integer.MAX_VALUE;
        int maxY = Integer.MIN_VALUE;
        for (Tile tile : tiles) {
            minX = Math.min(minX, tile.getColumn());
            maxX = Math.max(maxX, tile.getColumn());
            minY = Math.min(minY, tile.getRow());
            maxY = Math.max(maxY, tile.getRow());
        }
        return (maxX - minX) + (maxY - minY);
    }

    private static Point point(Site site) {
        if (site == null || site.getTile() == null) {
            return null;
        }
        return new Point(site.getTile().getColumn(), site.getTile().getRow());
    }

    private static List<Integer> xy(Site site) {
        Point point = point(site);
        return point == null ? List.of() : List.of(point.x, point.y);
    }

    private static int manhattan(Point a, Point b) {
        return Math.abs(a.x - b.x) + Math.abs(a.y - b.y);
    }

    private static Map<String, Object> bboxJson(List<Point> points) {
        if (points.isEmpty()) {
            return Map.of("width", 0, "height", 0);
        }
        int minX = Integer.MAX_VALUE;
        int maxX = Integer.MIN_VALUE;
        int minY = Integer.MAX_VALUE;
        int maxY = Integer.MIN_VALUE;
        for (Point point : points) {
            minX = Math.min(minX, point.x);
            maxX = Math.max(maxX, point.x);
            minY = Math.min(minY, point.y);
            maxY = Math.max(maxY, point.y);
        }
        return Map.of("width", maxX - minX, "height", maxY - minY);
    }

    private static List<SitePinInst> safePins(Net net) {
        try {
            List<SitePinInst> pins = net.getPins();
            return pins == null ? List.of() : pins;
        } catch (RuntimeException exc) {
            return List.of();
        }
    }

    private static List<SitePinInst> safeSinkPins(Net net) {
        try {
            List<SitePinInst> pins = net.getSinkPins();
            return pins == null ? List.of() : pins;
        } catch (RuntimeException exc) {
            return List.of();
        }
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
            throw new IllegalArgumentException("hardblock interface clone field must be an object: " + key);
        }
        Map<String, Object> result = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : mapValue.entrySet()) {
            result.put(String.valueOf(entry.getKey()), entry.getValue());
        }
        return result;
    }

    private static Map<String, Object> objectFieldOrEmpty(Map<String, Object> values, String key) {
        Object value = values.get(key);
        if (!(value instanceof Map<?, ?> mapValue)) {
            return Map.of();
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
        return stringList(values.get(key));
    }

    private static String stringField(Map<String, Object> values, String key) {
        String value = optionalString(values, key);
        if (value.isEmpty()) {
            throw new IllegalArgumentException("hardblock interface clone field is required: " + key);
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

    private static boolean booleanField(Map<String, Object> values, String key, boolean defaultValue) {
        Object value = values.get(key);
        if (value instanceof Boolean bool) {
            return bool;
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

    private static String upper(String value) {
        return value == null ? "" : value.toUpperCase(Locale.ROOT);
    }

    private static String unwrap(String json) {
        return json.substring(1, json.length() - 1);
    }

    private static final class Request {
        private final List<String> groupIds;
        private final List<String> families;
        private final int maxPathsPerGroup;
        private final int maxCandidatesPerGroup;
        private final double slackWindowNs;
        private final int minFanout;
        private final int maxFanout;
        private final boolean allowControlNets;

        private Request(
            List<String> groupIds,
            List<String> families,
            int maxPathsPerGroup,
            int maxCandidatesPerGroup,
            double slackWindowNs,
            int minFanout,
            int maxFanout,
            boolean allowControlNets
        ) {
            this.groupIds = groupIds;
            this.families = families;
            this.maxPathsPerGroup = maxPathsPerGroup;
            this.maxCandidatesPerGroup = maxCandidatesPerGroup;
            this.slackWindowNs = slackWindowNs;
            this.minFanout = minFanout;
            this.maxFanout = maxFanout;
            this.allowControlNets = allowControlNets;
        }

        private static Request from(Map<String, Object> params) {
            List<String> families = optionalStringList(params, "families");
            if (families.isEmpty()) {
                families = List.of(FAMILY_INPUT_DRIVER);
            }
            for (String family : families) {
                if (!FAMILY_INPUT_DRIVER.equals(family)) {
                    throw new IllegalArgumentException("unsupported hardblock clone family in first milestone: " + family);
                }
            }
            int maxPaths = intField(params, "max_paths_per_group", DEFAULT_MAX_PATHS_PER_GROUP);
            int maxCandidates = intField(params, "max_candidates_per_group", DEFAULT_MAX_CANDIDATES_PER_GROUP);
            double slackWindow = doubleField(params, "slack_window_ns", DEFAULT_SLACK_WINDOW_NS);
            int minFanout = intField(params, "min_fanout", DEFAULT_MIN_FANOUT);
            int maxFanout = intField(params, "max_fanout", DEFAULT_MAX_FANOUT);
            if (maxPaths < 1 || maxCandidates < 1 || slackWindow < 0.0 || minFanout < 1 || maxFanout < minFanout) {
                throw new IllegalArgumentException("hardblock LUT/FF clone request has invalid limits");
            }
            return new Request(
                optionalStringList(params, "group_ids"),
                families,
                maxPaths,
                maxCandidates,
                slackWindow,
                minFanout,
                maxFanout,
                booleanField(params, "allow_control_nets", false)
            );
        }
    }

    private static final class MutableNetContext {
        private final Net net;
        private int appears;
        private int worstRank = Integer.MAX_VALUE;
        private double worstSlack = Double.POSITIVE_INFINITY;
        private final LinkedHashSet<String> criticalSinkPins = new LinkedHashSet<>();

        private MutableNetContext(Net net) {
            this.net = net;
        }

        private void record(int rank, double slack, String sinkPin) {
            appears++;
            if (rank < worstRank || (rank == worstRank && slack < worstSlack)) {
                worstRank = rank;
                worstSlack = slack;
            }
            if (sinkPin != null && !sinkPin.isBlank()) {
                criticalSinkPins.add(sinkPin);
            }
        }

        private NetContext toContext() {
            return new NetContext(
                net,
                worstRank == Integer.MAX_VALUE ? 999999 : worstRank,
                worstSlack == Double.POSITIVE_INFINITY ? 0.0 : worstSlack,
                appears,
                criticalSinkPins
            );
        }
    }

    private static final class NetContext {
        private final Net net;
        private final int worstRank;
        private final double worstSlack;
        private final int appears;
        private final Set<String> criticalSinkPins;

        private NetContext(Net net, int worstRank, double worstSlack, int appears, Set<String> criticalSinkPins) {
            this.net = net;
            this.worstRank = worstRank;
            this.worstSlack = worstSlack;
            this.appears = appears;
            this.criticalSinkPins = criticalSinkPins;
        }
    }

    private static final class SoftDriver {
        private final Cell cell;
        private final String kind;

        private SoftDriver(Cell cell, String kind) {
            this.cell = cell;
            this.kind = kind;
        }
    }

    private static final class CloneCandidate {
        private final String candidateId;
        private final String groupId;
        private final String family;
        private final String netName;
        private final SoftDriver driver;
        private final NetContext context;
        private final int fanout;
        private final Map<String, Object> hardblock;
        private final Map<String, Object> interfaceNet;
        private final Map<String, Object> geometry;

        private CloneCandidate(
            String candidateId,
            String groupId,
            String family,
            Net net,
            SoftDriver driver,
            NetContext context,
            Map<String, Object> hardblock,
            Map<String, Object> interfaceNet,
            Map<String, Object> geometry
        ) {
            this.candidateId = candidateId;
            this.groupId = groupId;
            this.family = family;
            this.netName = net.getName();
            this.driver = driver;
            this.context = context;
            this.fanout = Math.max(0, net.getFanOut());
            this.hardblock = hardblock;
            this.interfaceNet = interfaceNet;
            this.geometry = geometry;
        }

        private CloneCandidate withCandidateId(String value) {
            return new CloneCandidate(
                value,
                groupId,
                family,
                context.net,
                driver,
                context,
                hardblock,
                interfaceNet,
                geometry
            );
        }

        private Map<String, Object> toJsonMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("candidate_id", candidateId);
            values.put("group_id", groupId);
            values.put("family", family);
            values.put("path", Map.of(
                "worst_rank", context.worstRank,
                "worst_slack_ns", context.worstSlack,
                "appears_in_path_count", context.appears
            ));
            values.put("hardblock", hardblock);
            values.put("soft_cell", Map.of(
                "kind", driver.kind,
                "type", driver.cell.getType(),
                "xy", xy(driver.cell.getSite())
            ));
            values.put("interface_net", interfaceNet);
            values.put("geometry", geometry);
            values.put("clone_scope_options", List.of(SCOPE_RW_AUTO));
            return values;
        }

        private int compareForMenu(CloneCandidate other) {
            int value = Integer.compare(other.context.appears, context.appears);
            if (value != 0) {
                return value;
            }
            value = Integer.compare(context.worstRank, other.context.worstRank);
            if (value != 0) {
                return value;
            }
            value = Double.compare(context.worstSlack, other.context.worstSlack);
            if (value != 0) {
                return value;
            }
            value = Integer.compare(pinRolePriority(hardblock), pinRolePriority(other.hardblock));
            if (value != 0) {
                return value;
            }
            value = Integer.compare(
                intFromMap(other.interfaceNet, "routed_length_tiles"),
                intFromMap(interfaceNet, "routed_length_tiles")
            );
            if (value != 0) {
                return value;
            }
            value = Integer.compare(other.fanout, fanout);
            if (value != 0) {
                return value;
            }
            return netName.compareTo(other.netName);
        }

        private static int pinRolePriority(Map<String, Object> hardblock) {
            String role = String.valueOf(hardblock.getOrDefault("pin_role", "unknown"));
            if ("address".equals(role) || "data".equals(role)) {
                return 0;
            }
            if ("unknown".equals(role)) {
                return 1;
            }
            return 2;
        }

        private static int intFromMap(Map<String, Object> map, String key) {
            Object value = map.get(key);
            return value instanceof Number number ? number.intValue() : 0;
        }
    }

    private static final class AppliedClone {
        private final CloneCandidate candidate;
        private final String cloneScope;

        private AppliedClone(CloneCandidate candidate, String cloneScope) {
            this.candidate = candidate;
            this.cloneScope = cloneScope;
        }

        private Map<String, Object> toJsonMap() {
            return Map.of(
                "candidate_id", candidate.candidateId,
                "group_id", candidate.groupId,
                "family", candidate.family,
                "net", candidate.netName,
                "clone_scope", cloneScope,
                "driver_cell", candidate.driver.cell.getName(),
                "driver_type", candidate.driver.cell.getType(),
                "driver_kind", candidate.driver.kind,
                "original_fanout", candidate.fanout,
                "split_factor", 2
            );
        }
    }

    private static final class Point {
        private final int x;
        private final int y;

        private Point(int x, int y) {
            this.x = x;
            this.y = y;
        }
    }
}
