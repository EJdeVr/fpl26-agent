package com.fpl26.rw;

import com.fpl26.rw.edit.EditJson;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.edif.EDIFHierNet;
import com.xilinx.rapidwright.edif.EDIFHierPortInst;
import com.xilinx.rapidwright.edif.EDIFPortInst;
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

final class FanoutSplitService {
    private static final int DEFAULT_MIN_FANOUT = 100;
    private static final int DEFAULT_MAX_NETS_TO_SPLIT = 3;
    private static final int DEFAULT_MAX_SPLIT_FACTOR = 8;
    private static final double DEFAULT_SLACK_WINDOW_NS = 0.25;

    private final DcpStore dcpStore;

    FanoutSplitService(DcpStore dcpStore) {
        this.dcpStore = dcpStore;
    }

    String applyFanoutSplit(String paramsJson) throws IOException {
        return applyFanoutSplit(paramsJson, false);
    }

    String applyFfFanoutSplit(String paramsJson) throws IOException {
        return applyFanoutSplit(paramsJson, true);
    }

    private String applyFanoutSplit(String paramsJson, boolean ffDriverOnly) throws IOException {
        Design design = dcpStore.requireCurrentDesign();
        Map<String, Object> params = parseObject(paramsJson, "fanout split params");
        Map<String, Object> featureSnapshot = objectField(params, "feature_snapshot");
        String candidateDcpPath = stringField(params, "candidate_dcp_path");
        String requestedGroup = optionalString(params, "target_group_id");
        int minFanout = intField(params, "min_fanout", DEFAULT_MIN_FANOUT);
        double slackWindowNs = doubleField(params, "slack_window_ns", DEFAULT_SLACK_WINDOW_NS);
        int maxNetsToSplit = intField(params, "max_nets_to_split", DEFAULT_MAX_NETS_TO_SPLIT);
        int maxSplitFactor = intField(params, "max_split_factor", DEFAULT_MAX_SPLIT_FACTOR);
        boolean onlyUseEmptySites = booleanField(params, "only_use_empty_sites", true);
        boolean allowControlNets = booleanField(params, "allow_control_nets", false);
        if (
            minFanout < 1
                || maxNetsToSplit < 1
                || maxSplitFactor < 2
                || slackWindowNs < 0.0
        ) {
            throw new IllegalArgumentException("fanout split parameters are invalid");
        }

        Map<String, Object> group = targetGroup(featureSnapshot, requestedGroup);
        String groupId = stringField(group, "candidate_group_id");
        List<Map<String, Object>> paths = mapList(group.get("covered_seed_paths"));
        if (paths.isEmpty()) {
            throw new IllegalArgumentException("fanout split requires covered_seed_paths");
        }
        paths.sort(Comparator
            .comparingDouble((Map<String, Object> path) -> numberField(path, "slack_ns", "slack"))
            .thenComparingInt(path -> intField(path, "path_rank", intField(path, "rank", 999999))));
        double worstSlack = numberField(paths.get(0), "slack_ns", "slack");

        LinkedHashMap<String, SelectedNet> selected = new LinkedHashMap<>();
        for (Map<String, Object> path : paths) {
            if (selected.size() >= maxNetsToSplit) {
                break;
            }
            double slack = numberField(path, "slack_ns", "slack");
            if (slack > worstSlack + slackWindowNs) {
                continue;
            }
            for (String netName : stringList(path.get("ordered_nets"))) {
                if (selected.size() >= maxNetsToSplit) {
                    break;
                }
                if (selected.containsKey(netName)) {
                    continue;
                }
                Net net = design.getNet(netName);
                Cell driver = selectableDriver(net, minFanout, ffDriverOnly, allowControlNets);
                if (driver == null) {
                    continue;
                }
                int fanout = Math.max(0, net.getFanOut());
                int splitFactor = splitFactorFor(fanout, maxSplitFactor, ffDriverOnly);
                selected.put(
                    netName,
                    new SelectedNet(
                        netName,
                        fanout,
                        splitFactor,
                        driver.getName(),
                        driver.getType()
                    )
                );
            }
        }
        if (selected.isEmpty()) {
            throw new IllegalArgumentException(
                (ffDriverOnly ? "ff fanout split" : "fanout split")
                    + " found no selected nets at min_fanout="
                    + minFanout
            );
        }

        Set<String> beforeCells = cellNameSet(design);
        Set<String> beforeNets = netNameSet(design);
        for (SelectedNet selectedNet : selected.values()) {
            Net net = design.getNet(selectedNet.name);
            if (net == null) {
                throw new IllegalStateException("selected fanout net disappeared: " + selectedNet.name);
            }
            try {
                FanOutOptimization.cutFanOutOfRoutedNet(
                    design,
                    net,
                    selectedNet.splitFactor,
                    onlyUseEmptySites
                );
            } catch (RuntimeException exc) {
                throw new IllegalStateException(
                    "fanout split failed for net "
                        + selectedNet.name
                        + " fanout="
                        + selectedNet.originalFanout
                        + " split_factor="
                        + selectedNet.splitFactor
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
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("status", "ok");
        response.put("schema_version", 1);
        response.put("recipe", ffDriverOnly ? "ff_fanout_split_v1" : "fanout_split_v1");
        response.put("driver_filter", ffDriverOnly ? "ff_only" : "lut_or_ff");
        response.put("target_group_id", groupId);
        response.put("min_fanout", minFanout);
        response.put("slack_window_ns", slackWindowNs);
        response.put("max_nets_to_split", maxNetsToSplit);
        response.put("max_split_factor", maxSplitFactor);
        response.put("only_use_empty_sites", onlyUseEmptySites);
        response.put("allow_control_nets", allowControlNets);
        response.put("selected_nets", selectedJson(selected.values()));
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
            "selected_nets", selected.size(),
            "replica_net_names", newNets.size(),
            "replica_cell_names", newCells.size(),
            "repair_nets", repairNets.size()
        ));
        response.put("candidate_checkpoint", parseObject("{" + candidate.toJsonFields() + "}", "candidate"));
        response.put("candidate_dcp_path", candidate.path());
        String json = EditJson.jsonValue(response, false);
        return json.substring(1, json.length() - 1);
    }

    private static Cell selectableDriver(
        Net net,
        int minFanout,
        boolean ffDriverOnly,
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
        if (net.getLogicalNet() == null && net.getLogicalHierNet() == null) {
            return null;
        }
        int fanout = Math.max(0, net.getFanOut());
        if (fanout < minFanout || (ffDriverOnly && fanout < 3)) {
            return null;
        }
        Cell driver = fanoutOptimizationDriver(net);
        if (driver == null || driver.getBEL() == null) {
            return null;
        }
        if (ffDriverOnly) {
            return driver.getBEL().isFF() ? driver : null;
        }
        if (driver.getBEL().isFF()) {
            return driver;
        }
        if (driver.getBEL().isLUT() && lutInputNetsHaveLogicalHierarchy(driver)) {
            return driver;
        }
        return null;
    }

    private static int splitFactorFor(int fanout, int maxSplitFactor, boolean ffDriverOnly) {
        return Math.max(2, Math.min(maxSplitFactor, Math.max(2, fanout / 100)));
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
        Cell driver;
        try {
            driver = output.getPhysicalCell(net.getDesign());
        } catch (RuntimeException exc) {
            return null;
        }
        if (driver == null || driver.getBEL() == null || driver.getSiteInst() == null || driver.getEDIFCellInst() == null) {
            return null;
        }
        return driver;
    }

    private static boolean lutInputNetsHaveLogicalHierarchy(Cell driver) {
        SiteInst siteInst = driver.getSiteInst();
        for (EDIFPortInst port : driver.getEDIFCellInst().getPortInsts()) {
            if (port == null || !port.isInput()) {
                continue;
            }
            String logicalPin = port.getName();
            String siteWire;
            try {
                siteWire = driver.getSiteWireNameFromLogicalPin(logicalPin);
            } catch (RuntimeException exc) {
                return false;
            }
            if (siteWire == null || siteWire.isEmpty()) {
                return false;
            }
            Net inputNet;
            try {
                inputNet = siteInst.getNetFromSiteWire(siteWire);
            } catch (RuntimeException exc) {
                return false;
            }
            if (inputNet == null || inputNet.getLogicalHierNet() == null) {
                return false;
            }
        }
        return true;
    }

    private static List<Map<String, Object>> selectedJson(Iterable<SelectedNet> selected) {
        List<Map<String, Object>> values = new ArrayList<>();
        for (SelectedNet item : selected) {
            values.add(Map.of(
                "net", item.name,
                "original_fanout", item.originalFanout,
                "split_factor", item.splitFactor,
                "driver_cell", item.driverCell,
                "driver_type", item.driverType
            ));
        }
        return values;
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
        throw new IllegalArgumentException("fanout split target group not found: " + target);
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
            throw new IllegalArgumentException("fanout split field must be an object: " + key);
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
            throw new IllegalArgumentException("fanout split field is required: " + key);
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

    private static final class SelectedNet {
        private final String name;
        private final int originalFanout;
        private final int splitFactor;
        private final String driverCell;
        private final String driverType;

        private SelectedNet(
            String name,
            int originalFanout,
            int splitFactor,
            String driverCell,
            String driverType
        ) {
            this.name = name;
            this.originalFanout = originalFanout;
            this.splitFactor = splitFactor;
            this.driverCell = driverCell;
            this.driverType = driverType;
        }
    }
}
