package com.fpl26.rw;

import com.fpl26.rw.edit.EditJson;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.edif.EDIFHierNet;
import com.xilinx.rapidwright.edif.EDIFHierPortInst;
import com.xilinx.rapidwright.eco.FanOutOptimization;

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

final class LutCloneService {
    private static final int DEFAULT_MIN_FANOUT = 16;
    private static final int DEFAULT_MAX_FANOUT = 80;
    private static final int DEFAULT_MIN_SINK_SPREAD_TILES = 24;
    private static final double DEFAULT_SLACK_WINDOW_NS = 0.25;

    private final DcpStore dcpStore;

    LutCloneService(DcpStore dcpStore) {
        this.dcpStore = dcpStore;
    }

    String applyLutClone(String paramsJson) throws IOException {
        Design design = dcpStore.requireCurrentDesign();
        Map<String, Object> params = parseObject(paramsJson, "lut clone params");
        Map<String, Object> featureSnapshot = objectField(params, "feature_snapshot");
        String candidateDcpPath = stringField(params, "candidate_dcp_path");
        String requestedGroup = optionalString(params, "target_group_id");
        int minFanout = intField(params, "min_fanout", DEFAULT_MIN_FANOUT);
        int maxFanout = intField(params, "max_fanout", DEFAULT_MAX_FANOUT);
        int minSinkSpreadTiles = intField(params, "min_sink_spread_tiles", DEFAULT_MIN_SINK_SPREAD_TILES);
        double slackWindowNs = doubleField(params, "slack_window_ns", DEFAULT_SLACK_WINDOW_NS);
        boolean onlyUseEmptySites = booleanField(params, "only_use_empty_sites", true);
        boolean allowControlNets = booleanField(params, "allow_control_nets", false);
        if (minFanout < 1 || maxFanout < minFanout || minSinkSpreadTiles < 0 || slackWindowNs < 0.0) {
            throw new IllegalArgumentException("lut clone parameters are invalid");
        }

        Map<String, Object> group = targetGroup(featureSnapshot, requestedGroup);
        String groupId = stringField(group, "candidate_group_id");
        List<Map<String, Object>> paths = mapList(group.get("covered_seed_paths"));
        if (paths.isEmpty()) {
            throw new IllegalArgumentException("lut clone requires covered_seed_paths");
        }
        paths.sort(Comparator
            .comparingDouble((Map<String, Object> path) -> numberField(path, "slack_ns", "slack"))
            .thenComparingInt(path -> intField(path, "path_rank", intField(path, "rank", 999999))));
        double worstSlack = numberField(paths.get(0), "slack_ns", "slack");

        SelectedClone selected = null;
        for (Map<String, Object> path : paths) {
            if (numberField(path, "slack_ns", "slack") > worstSlack + slackWindowNs) {
                continue;
            }
            for (String netName : stringList(path.get("ordered_nets"))) {
                Net net = design.getNet(netName);
                selected = selectableLutNet(
                    net,
                    minFanout,
                    maxFanout,
                    minSinkSpreadTiles,
                    allowControlNets
                );
                if (selected != null) {
                    break;
                }
            }
            if (selected != null) {
                break;
            }
        }
        if (selected == null) {
            throw new IllegalArgumentException(
                "lut clone found no selected net at fanout range "
                    + minFanout
                    + ".."
                    + maxFanout
                    + " and min_sink_spread_tiles="
                    + minSinkSpreadTiles
            );
        }

        Set<String> beforeCells = cellNameSet(design);
        Set<String> beforeNets = netNameSet(design);
        Net net = design.getNet(selected.name);
        if (net == null) {
            throw new IllegalStateException("selected LUT clone net disappeared: " + selected.name);
        }
        try {
            FanOutOptimization.cutFanOutOfRoutedNet(design, net, 2, onlyUseEmptySites);
        } catch (RuntimeException exc) {
            throw new IllegalStateException(
                "lut clone failed for net "
                    + selected.name
                    + " fanout="
                    + selected.originalFanout
                    + ": "
                    + exc.getMessage(),
                exc
            );
        }

        LinkedHashSet<String> newCells = newNames(cellNameSet(design), beforeCells);
        LinkedHashSet<String> newNets = newNames(netNameSet(design), beforeNets);
        LinkedHashSet<String> repairNets = new LinkedHashSet<>();
        repairNets.add(selected.name);
        repairNets.addAll(newNets);

        DcpStore.CheckpointState candidate = dcpStore.writeCurrent(Path.of(candidateDcpPath));
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("status", "ok");
        response.put("schema_version", 1);
        response.put("recipe", "lut_clone_v1");
        response.put("target_group_id", groupId);
        response.put("min_fanout", minFanout);
        response.put("max_fanout", maxFanout);
        response.put("min_sink_spread_tiles", minSinkSpreadTiles);
        response.put("slack_window_ns", slackWindowNs);
        response.put("only_use_empty_sites", onlyUseEmptySites);
        response.put("allow_control_nets", allowControlNets);
        response.put("selected_nets", List.of(selected.toJsonMap()));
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
            "selected_nets", 1,
            "replica_net_names", newNets.size(),
            "replica_cell_names", newCells.size(),
            "repair_nets", repairNets.size()
        ));
        response.put("candidate_checkpoint", parseObject("{" + candidate.toJsonFields() + "}", "candidate"));
        response.put("candidate_dcp_path", candidate.path());
        String json = EditJson.jsonValue(response, false);
        return json.substring(1, json.length() - 1);
    }

    private static SelectedClone selectableLutNet(
        Net net,
        int minFanout,
        int maxFanout,
        int minSinkSpreadTiles,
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
        if (driver == null || driver.getBEL() == null || !driver.getBEL().isLUT()) {
            return null;
        }
        int spread = sinkSpreadTiles(net);
        if (spread < minSinkSpreadTiles) {
            return null;
        }
        return new SelectedClone(net.getName(), fanout, driver.getName(), driver.getType(), spread);
    }

    private static int sinkSpreadTiles(Net net) {
        if (net == null || net.getSinkPins() == null || net.getSinkPins().isEmpty()) {
            return 0;
        }
        int minX = Integer.MAX_VALUE;
        int maxX = Integer.MIN_VALUE;
        int minY = Integer.MAX_VALUE;
        int maxY = Integer.MIN_VALUE;
        int count = 0;
        for (SitePinInst pin : net.getSinkPins()) {
            if (pin == null || pin.getTile() == null) {
                continue;
            }
            int x = pin.getTile().getColumn();
            int y = pin.getTile().getRow();
            minX = Math.min(minX, x);
            maxX = Math.max(maxX, x);
            minY = Math.min(minY, y);
            maxY = Math.max(maxY, y);
            count++;
        }
        if (count < 2) {
            return 0;
        }
        return (maxX - minX) + (maxY - minY);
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
        throw new IllegalArgumentException("lut clone target group not found: " + target);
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
            throw new IllegalArgumentException("lut clone field must be an object: " + key);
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
            throw new IllegalArgumentException("lut clone field is required: " + key);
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

    private static final class SelectedClone {
        private final String name;
        private final int originalFanout;
        private final String driverCell;
        private final String driverType;
        private final int sinkSpreadTiles;

        private SelectedClone(
            String name,
            int originalFanout,
            String driverCell,
            String driverType,
            int sinkSpreadTiles
        ) {
            this.name = name;
            this.originalFanout = originalFanout;
            this.driverCell = driverCell;
            this.driverType = driverType;
            this.sinkSpreadTiles = sinkSpreadTiles;
        }

        private Map<String, Object> toJsonMap() {
            return Map.of(
                "net", name,
                "original_fanout", originalFanout,
                "split_factor", 2,
                "driver_cell", driverCell,
                "driver_type", driverType,
                "sink_spread_tiles", sinkSpreadTiles
            );
        }
    }
}
