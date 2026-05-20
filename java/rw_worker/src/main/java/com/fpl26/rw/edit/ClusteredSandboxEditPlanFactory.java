package com.fpl26.rw.edit;

import com.fpl26.rw.context.WorkerTimingContext;
import com.fpl26.rw.sandbox.CellCloneOp;
import com.fpl26.rw.sandbox.CellPlaceOp;
import com.fpl26.rw.sandbox.BurdenProbePath;
import com.fpl26.rw.sandbox.NetCreateOp;
import com.fpl26.rw.sandbox.NetUnrouteOp;
import com.fpl26.rw.sandbox.NetRemap;
import com.fpl26.rw.sandbox.PathPinRemap;
import com.fpl26.rw.sandbox.PinConnectOp;
import com.fpl26.rw.sandbox.PinDisconnectOp;
import com.fpl26.rw.sandbox.RouteRepairScopeSpec;
import com.fpl26.rw.sandbox.SandboxEditPlan;
import com.fpl26.rw.sandbox.SandboxTimingIntent;
import com.fpl26.rw.sandbox.SinkMoveOp;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class ClusteredSandboxEditPlanFactory {
    private static final String EQUIVALENT_DRIVER_REWIRE = "equivalent_driver_rewire_v1";
    private static final String FF_DRIVER_FANOUT_REPLICATION = "ff_driver_fanout_replication_v1";

    private ClusteredSandboxEditPlanFactory() {
    }

    public static SandboxEditPlan fromClusteredPlanFields(
        String candidateId,
        WorkerTimingContext timingContext,
        String replicationType,
        String sourceObjectKind,
        String sourceCellName,
        String sourceNetName,
        String driverPin,
        int selectedReplicaCount,
        SinkPartitionPlan partition,
        List<Map<String, Object>> placementTargets,
        Map<String, Object> selectedObjectExtras,
        Map<String, Object> normalizedActionParams,
        String proofManifestId
    ) {
        if (partition == null) {
            throw new IllegalArgumentException("sandbox lowering requires sink partition");
        }
        Map<String, Object> selectedObject = new LinkedHashMap<>();
        selectedObject.put("source_object_kind", stringValue(sourceObjectKind));
        selectedObject.put("logical_name", stringValue(sourceCellName));
        selectedObject.put("source_cell", stringValue(sourceCellName));
        selectedObject.put("source_net", stringValue(sourceNetName));
        selectedObject.put("driver_pin", stringValue(driverPin));
        if (selectedObjectExtras != null) {
            selectedObject.putAll(selectedObjectExtras);
        }

        Map<String, Object> plan = new LinkedHashMap<>();
        plan.put("replication_type", stringValue(replicationType));
        plan.put("selected_object", selectedObject);
        plan.put("sink_clusters", partition.sinkClusters());
        plan.put("selected_replica_count", Math.max(0, selectedReplicaCount));
        plan.put("placement_targets", placementTargets == null ? List.of() : placementTargets);
        plan.put(
            "normalized_action_params",
            normalizedActionParams == null ? Map.of() : normalizedActionParams
        );
        plan.put("proof_manifest_id", stringValue(proofManifestId));
        return fromPlanMap(plan, candidateId, timingContext);
    }

    static SandboxEditPlan fromPlanMap(
        Map<String, Object> plan,
        String candidateId,
        WorkerTimingContext timingContext
    ) {
        if (plan == null) {
            throw new IllegalArgumentException("sandbox lowering requires object replication plan");
        }
        if (timingContext == null) {
            throw new IllegalArgumentException("sandbox lowering requires WorkerTimingContext");
        }
        WorkerTimingContext safeTimingContext = timingContext;
        String replicationType = stringValue(plan.get("replication_type"));
        Map<String, Object> selectedObject = mapValue(plan.get("selected_object"));
        String sourceCell = stringValue(selectedObject.get("source_cell"));
        if (sourceCell.isEmpty()) {
            sourceCell = stringValue(selectedObject.get("logical_name"));
        }
        String sourceNet = stringValue(selectedObject.get("source_net"));
        String driverPin = stringValue(selectedObject.get("driver_pin"));
        String outputPin = outputPinName(replicationType, driverPin);
        List<Map<String, Object>> sinkClusters = mapList(plan.get("sink_clusters"));
        List<Map<String, Object>> placementTargets = mapList(plan.get("placement_targets"));
        List<SinkMoveOp> sinkMoves = new ArrayList<>();
        List<NetCreateOp> netCreates = new ArrayList<>();
        List<NetUnrouteOp> netUnroutes = new ArrayList<>();
        List<CellCloneOp> cellClones = new ArrayList<>();
        List<CellPlaceOp> cellPlacements = new ArrayList<>();
        List<PinConnectOp> pinConnects = new ArrayList<>();
        Set<String> pinConnectKeys = new LinkedHashSet<>();
        Set<String> affectedNets = new LinkedHashSet<>();
        Set<String> reroutedNetNames = new LinkedHashSet<>();
        Set<String> movedCellNames = new LinkedHashSet<>();
        Set<String> movedPinNames = new LinkedHashSet<>();
        Set<String> createdOrDestinationNetNames = new LinkedHashSet<>();
        Set<String> boundaryNetNames = new LinkedHashSet<>();
        Set<String> movedSinkPinNames = new LinkedHashSet<>();
        Set<String> burdenedExistingNetNames = new LinkedHashSet<>();
        List<BurdenProbePath> burdenProbePaths = new ArrayList<>();
        Set<String> burdenProbeSinkPinNames = new LinkedHashSet<>();
        List<PathPinRemap> pathPinRemaps = new ArrayList<>();
        List<NetRemap> netRemaps = new ArrayList<>();
        if (!sourceNet.isEmpty()) {
            affectedNets.add(sourceNet);
        }
        collectMovedSinkPins(sinkClusters, movedSinkPinNames, movedCellNames, movedPinNames);
        collectOriginalSinkPins(sinkClusters, burdenProbeSinkPinNames);
        addBurdenProbePaths(
            burdenProbePaths,
            sourceNet,
            driverPin,
            burdenProbeSinkPinNames,
            "retained_original_sink"
        );

        int selectedReplicaCount = intValue(plan.get("selected_replica_count"), 0);
        if (EQUIVALENT_DRIVER_REWIRE.equals(replicationType)) {
            String targetNet = stringValue(selectedObject.get("alternative_net"));
            if (targetNet.isEmpty()) {
                throw new IllegalArgumentException("equivalent-driver sandbox plan lacks alternative_net");
            }
            affectedNets.add(targetNet);
            createdOrDestinationNetNames.add(targetNet);
            burdenedExistingNetNames.add(targetNet);
            if (!sourceNet.isEmpty()) {
                netRemaps.add(new NetRemap(sourceNet, targetNet));
            }
            sinkMoves.addAll(sinkMovesForTarget(sinkClusters, sourceNet, targetNet, "replica_"));
        } else {
            Map<String, String> replicaNetById = new LinkedHashMap<>();
            for (int index = 0; index < placementTargets.size(); index++) {
                Map<String, Object> target = placementTargets.get(index);
                String replicaId = stringValue(target.get("replica_id"));
                if (replicaId.isEmpty()) {
                    replicaId = "replica_" + index;
                }
                String targetSourceCell = stringValue(target.get("source_cell"));
                if (targetSourceCell.isEmpty()) {
                    targetSourceCell = sourceCell;
                }
                String cloneName = sandboxCloneCellName(targetSourceCell, replicaId, index);
                String primitiveType = stringValue(target.get("source_type"));
                String site = firstNonEmpty(
                    stringValue(target.get("site")),
                    stringValue(target.get("placement_target_site"))
                );
                String bel = firstNonEmpty(
                    stringValue(target.get("bel")),
                    stringValue(target.get("placement_target_bel"))
                );
                if (site.isEmpty() || bel.isEmpty()) {
                    throw new IllegalArgumentException(
                        "sandbox clone placement target lacks site/BEL for " + replicaId
                    );
                }
                cellClones.add(new CellCloneOp(targetSourceCell, cloneName, primitiveType, Map.of()));
                cellPlacements.add(new CellPlaceOp(cloneName, site, bel, Map.of()));
                movedCellNames.add(cloneName);
                for (Map<String, Object> wire : requiredSiteWireEvidence(target)) {
                    String logicalPin = stringValue(wire.get("logical_pin"));
                    String boundaryNet = stringValue(wire.get("source_boundary_net"));
                    String scope = stringValue(wire.get("scope"));
                    if (
                        logicalPin.isEmpty()
                            || boundaryNet.isEmpty()
                            || logicalPin.equals(outputPin)
                            || "output".equals(scope)
                    ) {
                        continue;
                    }
                    addPinConnect(pinConnects, pinConnectKeys, cloneName, logicalPin, boundaryNet);
                    affectedNets.add(boundaryNet);
                    boundaryNetNames.add(boundaryNet);
                    movedPinNames.add(cloneName + "/" + logicalPin);
                    addPathPinRemap(pathPinRemaps, targetSourceCell, cloneName, logicalPin);
                }
                boolean rootLike = targetSourceCell.equals(sourceCell)
                    || "lut_cell_replication_v1".equals(replicationType)
                    || "ff_driver_fanout_replication_v1".equals(replicationType);
                if (rootLike && !replicaNetById.containsKey(replicaId)) {
                    String replicaNet = sandboxReplicaNetName(targetSourceCell, replicaId);
                    replicaNetById.put(replicaId, replicaNet);
                    netCreates.add(new NetCreateOp(replicaNet));
                    addPinConnect(pinConnects, pinConnectKeys, cloneName, outputPin, replicaNet);
                    affectedNets.add(replicaNet);
                    createdOrDestinationNetNames.add(replicaNet);
                    movedPinNames.add(cloneName + "/" + outputPin);
                    addPathPinRemap(pathPinRemaps, targetSourceCell, cloneName, outputPin);
                    if (!sourceNet.isEmpty()) {
                        netRemaps.add(new NetRemap(sourceNet, replicaNet));
                    }
                }
                if (selectedReplicaCount > 0 && replicaNetById.size() >= selectedReplicaCount) {
                    // Short-cone plans may have multiple cell placements per copy; keep parsing
                    // all placements but avoid using the count as a per-tactic quota.
                }
            }
            for (Map.Entry<String, String> entry : replicaNetById.entrySet()) {
                sinkMoves.addAll(
                    sinkMovesForExactGroup(sinkClusters, sourceNet, entry.getValue(), entry.getKey())
                );
            }
        }

        for (String affectedNet : affectedNets) {
            if (!affectedNet.isEmpty()) {
                netUnroutes.add(new NetUnrouteOp(affectedNet));
                reroutedNetNames.add(affectedNet);
            }
        }
        int changedSinkCount = sinkMoves.size();
        return new SandboxEditPlan(
            candidateId,
            cellClones,
            cellPlacements,
            List.of(),
            List.<PinDisconnectOp>of(),
            pinConnects,
            sinkMoves,
            netCreates,
            netUnroutes,
            List.of(),
            new RouteRepairScopeSpec(new ArrayList<>(affectedNets), true),
            new SandboxTimingIntent(
                safeTimingContext.criticalPaths(),
                new ArrayList<>(affectedNets),
                new ArrayList<>(reroutedNetNames),
                new ArrayList<>(movedCellNames),
                new ArrayList<>(movedPinNames),
                new ArrayList<>(movedSinkPinNames),
                new ArrayList<>(createdOrDestinationNetNames),
                new ArrayList<>(burdenedExistingNetNames),
                new ArrayList<>(boundaryNetNames),
                burdenProbePaths,
                new ArrayList<>(burdenProbeSinkPinNames),
                pathPinRemaps,
                netRemaps
            ),
            List.of(),
            cellClones.size(),
            affectedNets.size(),
            changedSinkCount,
            firstNonEmpty(
                stringValue(plan.get("proof_manifest_id")),
                firstNonEmpty(stringValue(plan.get("plan_digest")), stringValue(plan.get("scope_digest")))
            )
        );
    }

    private static void collectMovedSinkPins(
        List<Map<String, Object>> sinkClusters,
        Set<String> movedSinkPinNames,
        Set<String> movedCellNames,
        Set<String> movedPinNames
    ) {
        if (sinkClusters == null || movedSinkPinNames == null) {
            return;
        }
        for (Map<String, Object> group : sinkClusters) {
            String clusterId = stringValue(group.get("cluster_id"));
            if (!clusterId.startsWith("replica_")) {
                continue;
            }
            for (String sinkPin : stringList(group.get("sink_pins"))) {
                if (sinkPin != null && !sinkPin.isEmpty()) {
                    movedSinkPinNames.add(sinkPin);
                    if (movedPinNames != null) {
                        movedPinNames.add(sinkPin);
                    }
                    LogicalPinParts parts = splitLogicalPin(sinkPin);
                    if (parts.valid() && movedCellNames != null) {
                        movedCellNames.add(parts.cellName);
                    }
                }
            }
        }
    }

    private static void collectOriginalSinkPins(
        List<Map<String, Object>> sinkClusters,
        Set<String> sinkPinNames
    ) {
        if (sinkClusters == null || sinkPinNames == null) {
            return;
        }
        for (Map<String, Object> group : sinkClusters) {
            if (!"original".equals(stringValue(group.get("cluster_id")))) {
                continue;
            }
            for (String sinkPin : stringList(group.get("sink_pins"))) {
                if (sinkPin != null && !sinkPin.isEmpty()) {
                    sinkPinNames.add(sinkPin);
                }
            }
        }
    }

    private static void addBurdenProbePaths(
        List<BurdenProbePath> paths,
        String netName,
        String sourcePinName,
        Set<String> sinkPinNames,
        String probeKind
    ) {
        if (
            paths == null
                || netName == null
                || netName.isEmpty()
                || sourcePinName == null
                || sourcePinName.isEmpty()
                || sinkPinNames == null
        ) {
            return;
        }
        for (String sinkPinName : sinkPinNames) {
            if (sinkPinName != null && !sinkPinName.isEmpty()) {
                paths.add(new BurdenProbePath(netName, sourcePinName, sinkPinName, probeKind));
            }
        }
    }

    private static void addPathPinRemap(
        List<PathPinRemap> remaps,
        String sourceCell,
        String replacementCell,
        String logicalPin
    ) {
        if (
            remaps == null
                || sourceCell == null
                || sourceCell.isEmpty()
                || replacementCell == null
                || replacementCell.isEmpty()
                || logicalPin == null
                || logicalPin.isEmpty()
        ) {
            return;
        }
        remaps.add(new PathPinRemap(sourceCell + "/" + logicalPin, replacementCell + "/" + logicalPin));
    }

    private static void addPinConnect(
        List<PinConnectOp> pinConnects,
        Set<String> pinConnectKeys,
        String cellName,
        String pinName,
        String netName
    ) {
        if (
            pinConnects == null
                || pinConnectKeys == null
                || cellName == null
                || cellName.isEmpty()
                || pinName == null
                || pinName.isEmpty()
                || netName == null
                || netName.isEmpty()
        ) {
            return;
        }
        String key = cellName + "/" + pinName + "->" + netName;
        if (pinConnectKeys.add(key)) {
            pinConnects.add(new PinConnectOp(cellName, pinName, netName));
        }
    }

    private static List<SinkMoveOp> sinkMovesForTarget(
        List<Map<String, Object>> sinkClusters,
        String sourceNet,
        String targetNet,
        String movedGroupPrefix
    ) {
        List<SinkMoveOp> moves = new ArrayList<>();
        for (Map<String, Object> group : sinkClusters) {
            String clusterId = stringValue(group.get("cluster_id"));
            if (!clusterId.startsWith(movedGroupPrefix)) {
                continue;
            }
            for (String sinkPin : stringList(group.get("sink_pins"))) {
                LogicalPinParts parts = splitLogicalPin(sinkPin);
                if (parts.valid()) {
                    moves.add(new SinkMoveOp(parts.cellName, parts.pinName, sourceNet, targetNet));
                }
            }
        }
        return moves;
    }

    private static List<SinkMoveOp> sinkMovesForExactGroup(
        List<Map<String, Object>> sinkClusters,
        String sourceNet,
        String targetNet,
        String clusterId
    ) {
        List<SinkMoveOp> moves = new ArrayList<>();
        for (Map<String, Object> group : sinkClusters) {
            if (!clusterId.equals(stringValue(group.get("cluster_id")))) {
                continue;
            }
            for (String sinkPin : stringList(group.get("sink_pins"))) {
                LogicalPinParts parts = splitLogicalPin(sinkPin);
                if (parts.valid()) {
                    moves.add(new SinkMoveOp(parts.cellName, parts.pinName, sourceNet, targetNet));
                }
            }
        }
        return moves;
    }

    private static List<Map<String, Object>> requiredSiteWireEvidence(Map<String, Object> value) {
        List<Map<String, Object>> rows = new ArrayList<>();
        collectRequiredSiteWireEvidence(value, rows);
        return rows;
    }

    private static void collectRequiredSiteWireEvidence(Object value, List<Map<String, Object>> rows) {
        if (value instanceof Map<?, ?> rawMap) {
            Map<String, Object> map = stringMap(rawMap);
            Object evidence = map.get("required_site_wire_evidence");
            if (evidence instanceof List<?> rawRows) {
                for (Object row : rawRows) {
                    if (row instanceof Map<?, ?> rawRow) {
                        rows.add(stringMap(rawRow));
                    }
                }
            }
            for (Object child : map.values()) {
                collectRequiredSiteWireEvidence(child, rows);
            }
        } else if (value instanceof List<?> values) {
            for (Object child : values) {
                collectRequiredSiteWireEvidence(child, rows);
            }
        }
    }

    private static String sandboxCloneCellName(String sourceCellName, String replicaId, int index) {
        String suffix = "_sandbox_" + replicaId;
        if (sourceCellName.endsWith(suffix)) {
            return sourceCellName + "_" + index;
        }
        return sourceCellName + suffix;
    }

    private static String sandboxReplicaNetName(String sourceCellName, String replicaId) {
        String leaf = sourceCellName.replace('/', '_').replace('\\', '_');
        int slash = sourceCellName.lastIndexOf('/');
        String parent = slash < 0 ? "" : sourceCellName.substring(0, slash + 1);
        return parent + leaf + "_sandbox_" + replicaId + "_fanout_net";
    }

    private static String outputPinName(String replicationType, String driverPin) {
        String leaf = "";
        int slash = driverPin == null ? -1 : driverPin.lastIndexOf('/');
        if (slash >= 0 && slash + 1 < driverPin.length()) {
            leaf = driverPin.substring(slash + 1);
        }
        if (!leaf.isEmpty()) {
            return leaf;
        }
        return "ff_driver_fanout_replication_v1".equals(replicationType) ? "Q" : "O";
    }

    private static LogicalPinParts splitLogicalPin(String logicalPin) {
        int slash = logicalPin == null ? -1 : logicalPin.lastIndexOf('/');
        if (slash <= 0 || slash + 1 >= logicalPin.length()) {
            return new LogicalPinParts("", "");
        }
        return new LogicalPinParts(logicalPin.substring(0, slash), logicalPin.substring(slash + 1));
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> mapValue(Object value) {
        if (value instanceof Map<?, ?> map) {
            return stringMap(map);
        }
        return Map.of();
    }

    private static List<Map<String, Object>> mapList(Object value) {
        List<Map<String, Object>> rows = new ArrayList<>();
        if (value instanceof List<?> values) {
            for (Object item : values) {
                if (item instanceof Map<?, ?> map) {
                    rows.add(stringMap(map));
                }
            }
        }
        return rows;
    }

    private static List<String> stringList(Object value) {
        List<String> rows = new ArrayList<>();
        if (value instanceof List<?> values) {
            for (Object item : values) {
                String text = stringValue(item);
                if (!text.isEmpty()) {
                    rows.add(text);
                }
            }
        }
        return rows;
    }

    private static Map<String, Object> stringMap(Map<?, ?> rawMap) {
        Map<String, Object> map = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : rawMap.entrySet()) {
            map.put(String.valueOf(entry.getKey()), entry.getValue());
        }
        return map;
    }

    private static String stringValue(Object value) {
        return value == null ? "" : String.valueOf(value);
    }

    private static int intValue(Object value, int fallback) {
        return value instanceof Number number ? number.intValue() : fallback;
    }

    private static String firstNonEmpty(String first, String second) {
        return first == null || first.isEmpty() ? second == null ? "" : second : first;
    }

    private record LogicalPinParts(String cellName, String pinName) {
        private boolean valid() {
            return !cellName.isEmpty() && !pinName.isEmpty();
        }
    }
}
