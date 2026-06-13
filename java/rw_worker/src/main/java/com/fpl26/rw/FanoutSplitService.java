package com.fpl26.rw;

import com.fpl26.rw.edit.EditJson;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.Tile;
import com.xilinx.rapidwright.edif.EDIFHierNet;
import com.xilinx.rapidwright.edif.EDIFHierPortInst;
import com.xilinx.rapidwright.edif.EDIFNetlist;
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
    private static final int DEFAULT_MAX_CANDIDATES_PER_GROUP = 4;
    private static final int DEFAULT_MAX_PATHS_PER_GROUP = 500;
    private static final int DEFAULT_HIGH_FANOUT_MIN = 100;
    private static final int DEFAULT_LUT_SPREAD_MIN_FANOUT = 16;
    private static final int DEFAULT_LUT_SPREAD_MAX_FANOUT = 80;
    private static final int DEFAULT_LUT_SPREAD_MIN_TILES = 24;
    private static final int DEFAULT_CRITICAL_FF_MIN_FANOUT = 3;
    private static final int DEFAULT_LUT_MAX_SPLIT_FACTOR = 4;
    private static final int DEFAULT_CRITICAL_FF_MAX_SPLIT_FACTOR = 4;
    private static final List<String> DEFAULT_LOAD_SPLIT_FAMILIES = List.of(
        "high_fanout",
        "lut_spread",
        "critical_ff_fanout"
    );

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

    String loadSplitOpportunities(String paramsJson) {
        Design design = dcpStore.requireCurrentDesign();
        Map<String, Object> params = parseObject(paramsJson, "load split opportunity params");
        LoadSplitRequest request = LoadSplitRequest.from(params);
        List<LoadSplitCandidate> candidates = buildLoadSplitCandidates(
            design,
            objectField(params, "feature_snapshot"),
            request
        );
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("group_ids", request.groupIds);
        response.put("families", request.families);
        response.put("max_candidates_per_group", request.maxCandidatesPerGroup);
        List<Map<String, Object>> candidateJson = new ArrayList<>();
        for (LoadSplitCandidate candidate : candidates) {
            candidateJson.add(candidate.toJsonMap());
        }
        response.put("candidates", candidateJson);
        if (candidateJson.isEmpty()) {
            response.put("not_applicable_summary", Map.of(
                "message",
                "no load split candidates matched the requested families"
            ));
        }
        return unwrap(EditJson.jsonValue(response, false));
    }

    String applyLoadSplitSelection(String paramsJson) throws IOException {
        Design design = dcpStore.requireCurrentDesign();
        Map<String, Object> params = parseObject(paramsJson, "load split selection params");
        LoadSplitRequest request = LoadSplitRequest.from(params);
        String candidateDcpPath = stringField(params, "candidate_dcp_path");
        boolean onlyUseEmptySites = booleanField(params, "only_use_empty_sites", true);
        List<Map<String, Object>> selectedSplits = mapList(params.get("selected_splits"));
        if (selectedSplits.isEmpty()) {
            throw new IllegalArgumentException("load split selection requires selected_splits");
        }

        List<LoadSplitCandidate> candidates = buildLoadSplitCandidates(
            design,
            objectField(params, "feature_snapshot"),
            request
        );
        Map<String, LoadSplitCandidate> byId = new LinkedHashMap<>();
        for (LoadSplitCandidate candidate : candidates) {
            byId.put(candidate.candidateId, candidate);
        }

        LinkedHashMap<String, AppliedLoadSplit> selected = new LinkedHashMap<>();
        for (Map<String, Object> selection : selectedSplits) {
            String candidateId = stringField(selection, "candidate_id");
            int splitFactor = intField(selection, "split_factor", 0);
            LoadSplitCandidate candidate = byId.get(candidateId);
            if (candidate == null) {
                throw new IllegalArgumentException("selected load split candidate_id not available: " + candidateId);
            }
            if (splitFactor < candidate.minSplitFactor || splitFactor > candidate.maxSplitFactor) {
                throw new IllegalArgumentException(
                    "selected split_factor "
                        + splitFactor
                        + " outside range for "
                        + candidateId
                        + ": "
                        + candidate.minSplitFactor
                        + ".."
                        + candidate.maxSplitFactor
                );
            }
            if (selected.containsKey(candidate.netName)) {
                throw new IllegalArgumentException("selected load splits include duplicate net");
            }
            selected.put(candidate.netName, new AppliedLoadSplit(candidate, splitFactor));
        }

        Set<String> beforeCells = cellNameSet(design);
        Set<String> beforeNets = netNameSet(design);
        for (AppliedLoadSplit split : selected.values()) {
            Net net = design.getNet(split.candidate.netName);
            if (net == null) {
                throw new IllegalStateException("selected load split net disappeared: " + split.candidate.netName);
            }
            try {
                FanOutOptimization.cutFanOutOfRoutedNet(
                    design,
                    net,
                    split.splitFactor,
                    onlyUseEmptySites
                );
            } catch (RuntimeException exc) {
                throw new IllegalStateException(
                    "load split failed for candidate "
                        + split.candidate.candidateId
                        + " net="
                        + split.candidate.netName
                        + " fanout="
                        + split.candidate.fanout
                        + " split_factor="
                        + split.splitFactor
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

        DcpStore.CheckpointState candidateState = dcpStore.writeCurrent(Path.of(candidateDcpPath));
        List<Map<String, Object>> applied = new ArrayList<>();
        for (AppliedLoadSplit split : selected.values()) {
            applied.add(split.toJsonMap());
        }
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("status", "ok");
        response.put("recipe", "source_load_split_v1");
        response.put("selected_splits", applied);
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
            "selected_splits", selected.size(),
            "replica_net_names", newNets.size(),
            "replica_cell_names", newCells.size(),
            "repair_nets", repairNets.size()
        ));
        response.put("candidate_checkpoint", parseObject("{" + candidateState.toJsonFields() + "}", "candidate"));
        response.put("candidate_dcp_path", candidateState.path());
        return unwrap(EditJson.jsonValue(response, false));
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

    private static List<LoadSplitCandidate> buildLoadSplitCandidates(
        Design design,
        Map<String, Object> featureSnapshot,
        LoadSplitRequest request
    ) {
        List<Map<String, Object>> groups = targetGroups(featureSnapshot, request.groupIds);
        List<LoadSplitCandidate> candidates = new ArrayList<>();
        int candidateIndex = 0;
        for (Map<String, Object> group : groups) {
            String groupId = stringField(group, "candidate_group_id");
            List<Map<String, Object>> paths = mapList(group.get("covered_seed_paths"));
            if (paths.isEmpty()) {
                continue;
            }
            paths.sort(Comparator
                .comparingDouble((Map<String, Object> path) -> numberField(path, "slack_ns", "slack"))
                .thenComparingInt(path -> intField(path, "path_rank", intField(path, "rank", 999999))));
            double worstSlack = numberField(paths.get(0), "slack_ns", "slack");
            List<ResolvedNetPathContext> resolvedContexts = resolvedNetPathContexts(
                design,
                paths,
                request.maxPathsPerGroup,
                worstSlack + request.slackWindowNs
            );
            int emittedForGroup = 0;
            for (ResolvedNetPathContext resolved : resolvedContexts) {
                if (emittedForGroup >= request.maxCandidatesPerGroup) {
                    break;
                }
                LoadSplitCandidate candidate = buildLoadSplitCandidate(
                    design,
                    "fanout_" + candidateIndex,
                    groupId,
                    resolved.net,
                    resolved.representativePath,
                    resolved.toNetPathContext(),
                    request
                );
                if (candidate == null) {
                    continue;
                }
                candidates.add(candidate);
                emittedForGroup++;
                candidateIndex++;
            }
        }
        return candidates;
    }

    private static LoadSplitCandidate buildLoadSplitCandidate(
        Design design,
        String candidateId,
        String groupId,
        Net net,
        Map<String, Object> path,
        NetPathContext context,
        LoadSplitRequest request
    ) {
        if (!baseSelectableNet(net, request.allowControlNets)) {
            return null;
        }
        Cell driver = fanoutOptimizationDriver(net);
        if (driver == null || driver.getBEL() == null || driver.getSite() == null) {
            return null;
        }
        DriverKind kind;
        if (driver.getBEL().isFF()) {
            kind = DriverKind.FF;
        } else if (driver.getBEL().isLUT() && lutInputNetsHaveLogicalHierarchy(driver)) {
            kind = DriverKind.LUT;
        } else {
            return null;
        }
        int fanout = Math.max(0, net.getFanOut());
        String family = firstMatchingFamily(kind, fanout, net, request);
        if (family.isEmpty()) {
            return null;
        }
        int[] range = splitFactorRange(kind, family, fanout, request);
        if (range[1] < range[0]) {
            return null;
        }
        NetPathContext pathContext = context == null
            ? new NetPathContext(pathIndex(path), numberField(path, "slack_ns", "slack"), 1, Set.of())
            : context;
        return new LoadSplitCandidate(
            candidateId,
            family,
            groupId,
            net.getName(),
            driver,
            kind,
            pathContext,
            fanout,
            sinkGeometry(net, driver, pathContext.criticalSinkPins),
            routingSummary(net),
            range[0],
            range[1]
        );
    }

    private static boolean baseSelectableNet(Net net, boolean allowControlNets) {
        if (net == null || net.isStaticNet() || net.isClockNet()) {
            return false;
        }
        String name = upper(net.getName());
        if (name.contains("CLK") || name.contains("CLOCK") || name.contains("RESET")
            || name.contains("RST") || name.contains("GND") || name.contains("VCC")
            || name.contains("CONST") || name.contains("DEBUG") || name.contains("ILA")) {
            return false;
        }
        if (!allowControlNets && (
            name.contains("CE") || name.contains("EN") || name.contains("WE")
                || name.contains("VALID") || name.contains("READY")
        )) {
            return false;
        }
        if (net.getPIPs() == null || net.getPIPs().isEmpty()) {
            return false;
        }
        return net.getLogicalNet() != null || net.getLogicalHierNet() != null;
    }

    private static String firstMatchingFamily(
        DriverKind kind,
        int fanout,
        Net net,
        LoadSplitRequest request
    ) {
        for (String family : request.families) {
            switch (family) {
                case "high_fanout":
                    if ((kind == DriverKind.FF || kind == DriverKind.LUT)
                        && fanout >= request.highFanoutMin) {
                        return family;
                    }
                    break;
                case "lut_spread":
                    if (kind == DriverKind.LUT
                        && fanout >= request.lutSpreadMinFanout
                        && fanout <= request.lutSpreadMaxFanout
                        && sinkSpreadTiles(net) >= request.lutSpreadMinTiles) {
                        return family;
                    }
                    break;
                case "critical_ff_fanout":
                    if (kind == DriverKind.FF && fanout >= request.criticalFfMinFanout) {
                        return family;
                    }
                    break;
                default:
                    throw new IllegalArgumentException("unsupported load split family: " + family);
            }
        }
        return "";
    }

    private static int[] splitFactorRange(
        DriverKind kind,
        String family,
        int fanout,
        LoadSplitRequest request
    ) {
        int max;
        if ("lut_spread".equals(family)) {
            max = Math.min(2, request.maxSplitFactor);
        } else if ("critical_ff_fanout".equals(family)) {
            max = Math.min(request.criticalFfMaxSplitFactor, request.maxSplitFactor);
        } else if (kind == DriverKind.LUT) {
            max = Math.min(request.lutMaxSplitFactor, request.maxSplitFactor);
        } else {
            max = request.maxSplitFactor;
        }
        max = Math.min(max, Math.max(2, fanout));
        return new int[] {2, max};
    }

    private static List<ResolvedNetPathContext> resolvedNetPathContexts(
        Design design,
        List<Map<String, Object>> paths,
        int maxPathsPerGroup,
        double slackLimit
    ) {
        Map<String, MutableResolvedNetPathContext> mutable = new LinkedHashMap<>();
        for (Map<String, Object> path : paths) {
            int rank = pathIndex(path);
            double slack = numberField(path, "slack_ns", "slack");
            if (rank > maxPathsPerGroup || slack > slackLimit) {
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
                MutableResolvedNetPathContext item = mutable.computeIfAbsent(
                    net.getName(),
                    key -> new MutableResolvedNetPathContext(net)
                );
                item.record(path, rank, slack, indexedString(sinkPins, index));
            }
        }
        List<ResolvedNetPathContext> result = new ArrayList<>();
        for (MutableResolvedNetPathContext value : mutable.values()) {
            result.add(value.toResolved());
        }
        result.sort(Comparator
            .comparingInt((ResolvedNetPathContext item) -> item.appears).reversed()
            .thenComparingInt(item -> item.worstRank)
            .thenComparingDouble(item -> item.worstSlack)
            .thenComparing(Comparator.comparingInt((ResolvedNetPathContext item) -> Math.max(0, item.net.getFanOut())).reversed())
            .thenComparing(Comparator.comparingInt((ResolvedNetPathContext item) -> sinkSpreadTiles(item.net)).reversed())
            .thenComparing(item -> item.net.getName()));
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
        if (sourceNet != null && isResolvedPhysicalNet(sourceNet)) {
            return sourceNet;
        }
        if (sinkNet != null && isResolvedPhysicalNet(sinkNet)) {
            return sinkNet;
        }
        if (sourceNet != null) {
            return sourceNet;
        }
        if (sinkNet != null) {
            return sinkNet;
        }
        return direct;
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

    private static SinkGeometry sinkGeometry(Net net, Cell driver, Set<String> criticalSinkPins) {
        List<Point> sinks = new ArrayList<>();
        List<Point> critical = new ArrayList<>();
        for (SitePinInst pin : net.getSinkPins()) {
            if (pin == null || pin.getTile() == null) {
                continue;
            }
            Point point = new Point(pin.getTile().getColumn(), pin.getTile().getRow());
            sinks.add(point);
            if (criticalSinkPins.contains(pin.getName())) {
                critical.add(point);
            }
        }
        if (critical.isEmpty() && !criticalSinkPins.isEmpty()) {
            Design design = net.getDesign();
            LinkedHashSet<String> seenCells = new LinkedHashSet<>();
            for (String pinName : criticalSinkPins) {
                int slash = pinName.lastIndexOf('/');
                if (slash <= 0) {
                    continue;
                }
                String cellName = pinName.substring(0, slash);
                if (!seenCells.add(cellName)) {
                    continue;
                }
                Cell cell = design.getCell(cellName);
                if (cell == null || cell.getSite() == null || cell.getSite().getTile() == null) {
                    continue;
                }
                Tile tile = cell.getSite().getTile();
                critical.add(new Point(tile.getColumn(), tile.getRow()));
            }
        }
        Site driverSite = driver.getSite();
        Point driverPoint = driverSite == null || driverSite.getTile() == null
            ? new Point(0, 0)
            : new Point(driverSite.getTile().getColumn(), driverSite.getTile().getRow());
        return new SinkGeometry(sinks, critical, driverPoint);
    }

    private static Map<String, Object> routingSummary(Net net) {
        LinkedHashSet<String> routeTiles = new LinkedHashSet<>();
        int minX = Integer.MAX_VALUE;
        int maxX = Integer.MIN_VALUE;
        int minY = Integer.MAX_VALUE;
        int maxY = Integer.MIN_VALUE;
        int pipCount = 0;
        for (PIP pip : net.getPIPs()) {
            if (pip == null) {
                continue;
            }
            pipCount++;
            Tile tile = pip.getTile();
            if (tile == null) {
                continue;
            }
            routeTiles.add(tile.getName());
            int x = tile.getColumn();
            int y = tile.getRow();
            minX = Math.min(minX, x);
            maxX = Math.max(maxX, x);
            minY = Math.min(minY, y);
            maxY = Math.max(maxY, y);
        }
        int spread = routeTiles.isEmpty() ? 0 : (maxX - minX) + (maxY - minY);
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("route_tile_count", routeTiles.size());
        values.put("pip_count", pipCount);
        values.put("route_spread_tiles", spread);
        return values;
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
        return count < 2 ? 0 : (maxX - minX) + (maxY - minY);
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

    private static List<String> optionalStringList(Map<String, Object> values, String key) {
        List<String> result = new ArrayList<>();
        for (String value : stringList(values.get(key))) {
            if (!value.isBlank()) {
                result.add(value);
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

    private static String unwrap(String objectJson) {
        return objectJson.substring(1, objectJson.length() - 1);
    }

    private static int pathIndex(Map<String, Object> path) {
        int rank = intField(path, "path_rank", intField(path, "rank", 1));
        return Math.max(1, rank);
    }

    private static List<Map<String, Object>> targetGroups(
        Map<String, Object> featureSnapshot,
        List<String> requestedGroups
    ) {
        Map<String, Object> snapshot = objectField(featureSnapshot, "candidate_path_group_snapshot");
        List<Map<String, Object>> groups = mapList(snapshot.get("candidate_path_groups"));
        if (groups.isEmpty()) {
            throw new IllegalArgumentException("load split requires candidate path groups");
        }
        if (requestedGroups.isEmpty()) {
            String referenceId = optionalString(snapshot, "current_most_critical_group_id");
            if (!referenceId.isEmpty()) {
                for (Map<String, Object> group : groups) {
                    if (referenceId.equals(optionalString(group, "candidate_group_id"))) {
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
            throw new IllegalArgumentException("load split target groups not found: " + requestedGroups);
        }
        return selected;
    }

    private enum DriverKind {
        FF,
        LUT
    }

    private static final class LoadSplitRequest {
        private final List<String> groupIds;
        private final List<String> families;
        private final int maxCandidatesPerGroup;
        private final int maxPathsPerGroup;
        private final double slackWindowNs;
        private final int highFanoutMin;
        private final int lutSpreadMinFanout;
        private final int lutSpreadMaxFanout;
        private final int lutSpreadMinTiles;
        private final int criticalFfMinFanout;
        private final int maxSplitFactor;
        private final int lutMaxSplitFactor;
        private final int criticalFfMaxSplitFactor;
        private final boolean allowControlNets;

        private LoadSplitRequest(
            List<String> groupIds,
            List<String> families,
            int maxCandidatesPerGroup,
            int maxPathsPerGroup,
            double slackWindowNs,
            int highFanoutMin,
            int lutSpreadMinFanout,
            int lutSpreadMaxFanout,
            int lutSpreadMinTiles,
            int criticalFfMinFanout,
            int maxSplitFactor,
            int lutMaxSplitFactor,
            int criticalFfMaxSplitFactor,
            boolean allowControlNets
        ) {
            this.groupIds = groupIds;
            this.families = families;
            this.maxCandidatesPerGroup = maxCandidatesPerGroup;
            this.maxPathsPerGroup = maxPathsPerGroup;
            this.slackWindowNs = slackWindowNs;
            this.highFanoutMin = highFanoutMin;
            this.lutSpreadMinFanout = lutSpreadMinFanout;
            this.lutSpreadMaxFanout = lutSpreadMaxFanout;
            this.lutSpreadMinTiles = lutSpreadMinTiles;
            this.criticalFfMinFanout = criticalFfMinFanout;
            this.maxSplitFactor = maxSplitFactor;
            this.lutMaxSplitFactor = lutMaxSplitFactor;
            this.criticalFfMaxSplitFactor = criticalFfMaxSplitFactor;
            this.allowControlNets = allowControlNets;
        }

        private static LoadSplitRequest from(Map<String, Object> params) {
            List<String> families = optionalStringList(params, "families");
            if (families.isEmpty()) {
                families = DEFAULT_LOAD_SPLIT_FAMILIES;
            }
            for (String family : families) {
                if (!DEFAULT_LOAD_SPLIT_FAMILIES.contains(family)) {
                    throw new IllegalArgumentException("unsupported load split family: " + family);
                }
            }
            int maxCandidates = intField(
                params,
                "max_candidates_per_group",
                DEFAULT_MAX_CANDIDATES_PER_GROUP
            );
            int maxPaths = intField(params, "max_paths_per_group", DEFAULT_MAX_PATHS_PER_GROUP);
            double slackWindow = doubleField(params, "slack_window_ns", DEFAULT_SLACK_WINDOW_NS);
            int highFanoutMin = intField(params, "high_fanout_min", DEFAULT_HIGH_FANOUT_MIN);
            int lutSpreadMinFanout = intField(
                params,
                "lut_spread_min_fanout",
                DEFAULT_LUT_SPREAD_MIN_FANOUT
            );
            int lutSpreadMaxFanout = intField(
                params,
                "lut_spread_max_fanout",
                DEFAULT_LUT_SPREAD_MAX_FANOUT
            );
            int lutSpreadMinTiles = intField(
                params,
                "lut_spread_min_tiles",
                DEFAULT_LUT_SPREAD_MIN_TILES
            );
            int criticalFfMinFanout = intField(
                params,
                "critical_ff_min_fanout",
                DEFAULT_CRITICAL_FF_MIN_FANOUT
            );
            int maxSplitFactor = intField(params, "max_split_factor", DEFAULT_MAX_SPLIT_FACTOR);
            int lutMaxSplit = intField(params, "lut_max_split_factor", DEFAULT_LUT_MAX_SPLIT_FACTOR);
            int criticalFfMaxSplit = intField(
                params,
                "critical_ff_max_split_factor",
                DEFAULT_CRITICAL_FF_MAX_SPLIT_FACTOR
            );
            if (maxCandidates < 1 || maxPaths < 1 || slackWindow < 0.0
                || highFanoutMin < 1 || lutSpreadMinFanout < 1
                || lutSpreadMaxFanout < lutSpreadMinFanout || lutSpreadMinTiles < 0
                || criticalFfMinFanout < 1 || maxSplitFactor < 2
                || lutMaxSplit < 2 || criticalFfMaxSplit < 2) {
                throw new IllegalArgumentException("load split request has invalid limits");
            }
            return new LoadSplitRequest(
                optionalStringList(params, "group_ids"),
                families,
                maxCandidates,
                maxPaths,
                slackWindow,
                highFanoutMin,
                lutSpreadMinFanout,
                lutSpreadMaxFanout,
                lutSpreadMinTiles,
                criticalFfMinFanout,
                maxSplitFactor,
                lutMaxSplit,
                criticalFfMaxSplit,
                booleanField(params, "allow_control_nets", false)
            );
        }
    }

    private static final class MutableResolvedNetPathContext {
        private final Net net;
        private Map<String, Object> representativePath = Map.of();
        private int worstRank = Integer.MAX_VALUE;
        private double worstSlack = Double.POSITIVE_INFINITY;
        private int appears = 0;
        private final LinkedHashSet<String> criticalSinkPins = new LinkedHashSet<>();

        private MutableResolvedNetPathContext(Net net) {
            this.net = net;
        }

        private void record(
            Map<String, Object> path,
            int rank,
            double slack,
            String sinkPinName
        ) {
            appears++;
            if (rank < worstRank || (rank == worstRank && slack < worstSlack)) {
                worstRank = rank;
                worstSlack = slack;
                representativePath = path;
            }
            if (sinkPinName != null && !sinkPinName.isBlank()) {
                criticalSinkPins.add(sinkPinName);
            }
        }

        private ResolvedNetPathContext toResolved() {
            return new ResolvedNetPathContext(
                net,
                representativePath,
                worstRank == Integer.MAX_VALUE ? 999999 : worstRank,
                worstSlack == Double.POSITIVE_INFINITY ? 0.0 : worstSlack,
                appears,
                criticalSinkPins
            );
        }
    }

    private static final class ResolvedNetPathContext {
        private final Net net;
        private final Map<String, Object> representativePath;
        private final int worstRank;
        private final double worstSlack;
        private final int appears;
        private final Set<String> criticalSinkPins;

        private ResolvedNetPathContext(
            Net net,
            Map<String, Object> representativePath,
            int worstRank,
            double worstSlack,
            int appears,
            Set<String> criticalSinkPins
        ) {
            this.net = net;
            this.representativePath = representativePath;
            this.worstRank = worstRank;
            this.worstSlack = worstSlack;
            this.appears = appears;
            this.criticalSinkPins = criticalSinkPins;
        }

        private NetPathContext toNetPathContext() {
            return new NetPathContext(worstRank, worstSlack, appears, criticalSinkPins);
        }
    }

    private static final class NetPathContext {
        private final int worstPathRank;
        private final double worstSlackNs;
        private final int appearsInPathCount;
        private final Set<String> criticalSinkPins;

        private NetPathContext(
            int worstPathRank,
            double worstSlackNs,
            int appearsInPathCount,
            Set<String> criticalSinkPins
        ) {
            this.worstPathRank = worstPathRank;
            this.worstSlackNs = worstSlackNs;
            this.appearsInPathCount = appearsInPathCount;
            this.criticalSinkPins = criticalSinkPins;
        }
    }

    private static final class LoadSplitCandidate {
        private final String candidateId;
        private final String family;
        private final String groupId;
        private final String netName;
        private final Cell driver;
        private final DriverKind driverKind;
        private final NetPathContext pathContext;
        private final int fanout;
        private final SinkGeometry sinkGeometry;
        private final Map<String, Object> routing;
        private final int minSplitFactor;
        private final int maxSplitFactor;

        private LoadSplitCandidate(
            String candidateId,
            String family,
            String groupId,
            String netName,
            Cell driver,
            DriverKind driverKind,
            NetPathContext pathContext,
            int fanout,
            SinkGeometry sinkGeometry,
            Map<String, Object> routing,
            int minSplitFactor,
            int maxSplitFactor
        ) {
            this.candidateId = candidateId;
            this.family = family;
            this.groupId = groupId;
            this.netName = netName;
            this.driver = driver;
            this.driverKind = driverKind;
            this.pathContext = pathContext;
            this.fanout = fanout;
            this.sinkGeometry = sinkGeometry;
            this.routing = routing;
            this.minSplitFactor = minSplitFactor;
            this.maxSplitFactor = maxSplitFactor;
        }

        private Map<String, Object> toJsonMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("candidate_id", candidateId);
            values.put("family", family);
            values.put("group_id", groupId);
            values.put("net", netName);
            values.put("driver", driverJson());
            values.put("path_context", Map.of(
                "worst_path_rank", pathContext.worstPathRank,
                "worst_slack_ns", pathContext.worstSlackNs,
                "appears_in_path_count", pathContext.appearsInPathCount
            ));
            values.put("fanout", Map.of(
                "total", fanout,
                "critical_sink_count", pathContext.criticalSinkPins.size()
            ));
            values.put("sink_geometry", sinkGeometry.toJsonMap(pathContext.criticalSinkPins.size()));
            values.put("routing", routing);
            values.put("split_factor_range", List.of(minSplitFactor, maxSplitFactor));
            return values;
        }

        private Map<String, Object> driverJson() {
            Map<String, Object> driverMap = new LinkedHashMap<>();
            driverMap.put("cell", driver.getName());
            driverMap.put("kind", driverKind == DriverKind.FF ? "ff" : "lut");
            driverMap.put("type", driver.getType());
            Site site = driver.getSite();
            driverMap.put("site", site == null ? "" : site.getName());
            driverMap.put("xy", xy(site));
            return driverMap;
        }
    }

    private static final class AppliedLoadSplit {
        private final LoadSplitCandidate candidate;
        private final int splitFactor;

        private AppliedLoadSplit(LoadSplitCandidate candidate, int splitFactor) {
            this.candidate = candidate;
            this.splitFactor = splitFactor;
        }

        private Map<String, Object> toJsonMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("candidate_id", candidate.candidateId);
            values.put("family", candidate.family);
            values.put("group_id", candidate.groupId);
            values.put("net", candidate.netName);
            values.put("driver_cell", candidate.driver.getName());
            values.put("driver_kind", candidate.driverKind == DriverKind.FF ? "ff" : "lut");
            values.put("original_fanout", candidate.fanout);
            values.put("split_factor", splitFactor);
            return values;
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

    private static final class SinkGeometry {
        private final List<Point> sinks;
        private final List<Point> criticalSinks;
        private final Point driver;

        private SinkGeometry(List<Point> sinks, List<Point> criticalSinks, Point driver) {
            this.sinks = sinks;
            this.criticalSinks = criticalSinks;
            this.driver = driver;
        }

        private Map<String, Object> toJsonMap(int criticalSinkCount) {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("bbox_tiles", bboxJson(sinks));
            values.put("centroid_xy", centroidJson(sinks));
            values.put("median_xy", medianJson(sinks));
            Point centroid = centroidPoint(sinks);
            values.put("driver_to_centroid", Map.of(
                "dx", centroid.x - driver.x,
                "dy", centroid.y - driver.y,
                "manhattan_tiles", manhattan(driver, centroid)
            ));
            values.put("driver_distance_tiles", quantileJson(distancesFrom(driver, sinks)));
            values.put("quadrant_counts_from_driver", quadrantCounts());
            values.put("coarse_occupancy", coarseOccupancy(criticalSinkCount));
            if (!criticalSinks.isEmpty()) {
                values.put("critical_sink_geometry", Map.of(
                    "bbox_tiles", bboxJson(criticalSinks),
                    "driver_distance_tiles", quantileJson(distancesFrom(driver, criticalSinks))
                ));
            }
            return values;
        }

        private Map<String, Object> quadrantCounts() {
            int ne = 0;
            int nw = 0;
            int se = 0;
            int sw = 0;
            int near = 0;
            for (Point sink : sinks) {
                int dx = sink.x - driver.x;
                int dy = sink.y - driver.y;
                if (Math.abs(dx) + Math.abs(dy) <= 4) {
                    near++;
                } else if (dx >= 0 && dy >= 0) {
                    ne++;
                } else if (dx < 0 && dy >= 0) {
                    nw++;
                } else if (dx >= 0) {
                    se++;
                } else {
                    sw++;
                }
            }
            return Map.of("ne", ne, "nw", nw, "se", se, "sw", sw, "near", near);
        }

        private Map<String, Object> coarseOccupancy(int criticalSinkCount) {
            if (sinks.isEmpty()) {
                return Map.of("grid", "3x3_over_sink_bbox", "occupied_cells", List.of());
            }
            int minX = min(sinks, true);
            int maxX = max(sinks, true);
            int minY = min(sinks, false);
            int maxY = max(sinks, false);
            int[][] counts = new int[3][3];
            int[][] criticalCounts = new int[3][3];
            for (Point sink : sinks) {
                int col = band(sink.x, minX, maxX);
                int row = band(sink.y, minY, maxY);
                counts[row][col]++;
            }
            for (Point sink : criticalSinks) {
                int col = band(sink.x, minX, maxX);
                int row = band(sink.y, minY, maxY);
                criticalCounts[row][col]++;
            }
            List<Map<String, Object>> occupied = new ArrayList<>();
            for (int row = 0; row < 3; row++) {
                for (int col = 0; col < 3; col++) {
                    if (counts[row][col] == 0) {
                        continue;
                    }
                    occupied.add(Map.of(
                        "cell",
                        cellName(row, col),
                        "sink_count",
                        counts[row][col],
                        "critical_sink_count",
                        criticalSinkCount == 0 ? 0 : criticalCounts[row][col]
                    ));
                }
            }
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("grid", "3x3_over_sink_bbox");
            values.put("occupied_cells", occupied);
            return values;
        }
    }

    private static List<Integer> xy(Site site) {
        if (site == null || site.getTile() == null) {
            return List.of();
        }
        return List.of(site.getTile().getColumn(), site.getTile().getRow());
    }

    private static int manhattan(Point a, Point b) {
        return Math.abs(a.x - b.x) + Math.abs(a.y - b.y);
    }

    private static List<Integer> distancesFrom(Point origin, List<Point> points) {
        List<Integer> distances = new ArrayList<>();
        for (Point point : points) {
            distances.add(manhattan(origin, point));
        }
        distances.sort(Integer::compareTo);
        return distances;
    }

    private static Map<String, Object> quantileJson(List<Integer> sortedDistances) {
        if (sortedDistances.isEmpty()) {
            return Map.of("median", 0, "p90", 0, "max", 0);
        }
        return Map.of(
            "median", quantile(sortedDistances, 0.50),
            "p90", quantile(sortedDistances, 0.90),
            "max", sortedDistances.get(sortedDistances.size() - 1)
        );
    }

    private static int quantile(List<Integer> sorted, double q) {
        if (sorted.isEmpty()) {
            return 0;
        }
        int index = (int) Math.floor(q * (sorted.size() - 1));
        index = Math.max(0, Math.min(index, sorted.size() - 1));
        return sorted.get(index);
    }

    private static Point centroidPoint(List<Point> points) {
        if (points.isEmpty()) {
            return new Point(0, 0);
        }
        double x = 0.0;
        double y = 0.0;
        for (Point point : points) {
            x += point.x;
            y += point.y;
        }
        return new Point((int) Math.round(x / points.size()), (int) Math.round(y / points.size()));
    }

    private static List<Integer> centroidJson(List<Point> points) {
        Point point = centroidPoint(points);
        return List.of(point.x, point.y);
    }

    private static List<Integer> medianJson(List<Point> points) {
        if (points.isEmpty()) {
            return List.of(0, 0);
        }
        List<Integer> xs = new ArrayList<>();
        List<Integer> ys = new ArrayList<>();
        for (Point point : points) {
            xs.add(point.x);
            ys.add(point.y);
        }
        xs.sort(Integer::compareTo);
        ys.sort(Integer::compareTo);
        return List.of(xs.get(xs.size() / 2), ys.get(ys.size() / 2));
    }

    private static Map<String, Object> bboxJson(List<Point> points) {
        if (points.isEmpty()) {
            return Map.of("width", 0, "height", 0);
        }
        return Map.of(
            "width", max(points, true) - min(points, true),
            "height", max(points, false) - min(points, false)
        );
    }

    private static int min(List<Point> points, boolean xAxis) {
        int result = Integer.MAX_VALUE;
        for (Point point : points) {
            result = Math.min(result, xAxis ? point.x : point.y);
        }
        return result == Integer.MAX_VALUE ? 0 : result;
    }

    private static int max(List<Point> points, boolean xAxis) {
        int result = Integer.MIN_VALUE;
        for (Point point : points) {
            result = Math.max(result, xAxis ? point.x : point.y);
        }
        return result == Integer.MIN_VALUE ? 0 : result;
    }

    private static int band(int value, int min, int max) {
        if (max <= min) {
            return 1;
        }
        double fraction = (double) (value - min) / (double) (max - min);
        if (fraction < 1.0 / 3.0) {
            return 0;
        }
        if (fraction < 2.0 / 3.0) {
            return 1;
        }
        return 2;
    }

    private static String cellName(int row, int col) {
        String horizontal = col == 0 ? "left" : col == 1 ? "center" : "right";
        String vertical = row == 0 ? "bottom" : row == 1 ? "mid" : "top";
        return horizontal + "_" + vertical;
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
