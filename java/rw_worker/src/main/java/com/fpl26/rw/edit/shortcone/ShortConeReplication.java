package com.fpl26.rw.edit.shortcone;

import com.fpl26.rw.edit.PostMutationEvidence;
import com.fpl26.rw.edit.ReplicationModels.LogicalPin;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.fpl26.rw.edit.ReplicationModels.TacticMutationResult;
import com.fpl26.rw.edit.lut.LutCellReplication;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.Unisim;
import com.xilinx.rapidwright.eco.ECOTools;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static com.fpl26.rw.edit.BoundaryEvidence.boundaryPin;
import static com.fpl26.rw.edit.NetSafety.clockLike;
import static com.fpl26.rw.edit.NetSafety.controlLike;
import static com.fpl26.rw.edit.NetSafety.routeFixed;
import static com.fpl26.rw.edit.NetSafety.staticLike;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.PostMutationEvidence.firstEvidenceError;
import static com.fpl26.rw.edit.PostMutationEvidence.postMutationEvidenceForDrivers;
import static com.fpl26.rw.edit.lut.LutCellReplication.logicalPinMapping;
import static com.fpl26.rw.edit.lut.LutCellReplication.lutInit;
import static com.fpl26.rw.edit.lut.LutCellReplication.sourcePhysicalDriverPin;
import static com.fpl26.rw.edit.lut.LutCellReplication.uniqueStrings;

public final class ShortConeReplication {
    private static final int CONTROL_SCOPE_MAX_PHYSICAL_SINK_PINS = 4;

    private ShortConeReplication() {
    }

    @FunctionalInterface
    public interface SinkGroupMover {
        void move(Design design, List<SinkGroup> sinkGroups, String groupId, String targetNetName);
    }

    @FunctionalInterface
    public interface PlacementTargetResolver {
        PlacementTarget resolve(String sourceCellName, int fallbackIndex);
    }

    public static TacticMutationResult applyShortConeReplication(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        String replicationType,
        String driverPin,
        int selectedReplicaCount,
        List<SinkGroup> sinkGroups,
        List<PlacementTarget> placementTargets,
        PlacementTargetResolver placementResolver,
        String clusterPolicy,
        boolean onlyUseEmptySites,
        int maxConeCells,
        int maxConeDepth,
        int declaredConeCellCount,
        int declaredConeDepth,
        List<String> declaredConeCells,
        RecoveredSinkSet recoveredOriginalSinks,
        boolean sourceIsBroadControl,
        String ecotoolsPrecondition,
        SinkGroupMover sinkGroupMover
    ) {
        if (ecotoolsPrecondition != null) {
            return TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNet.getName(),
                sourceIsBroadControl,
                ecotoolsPrecondition
            );
        }
        if (selectedReplicaCount != 1) {
            return TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNet.getName(),
                sourceIsBroadControl,
                "short_cone_replication_v1 apply supports one selected cone replica"
            );
        }
        ShortConeModel cone = discoverShortCone(design, sourceCell, sourceNet, maxConeCells, maxConeDepth);
        if (cone.evidenceError != null) {
            return TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNet.getName(),
                sourceIsBroadControl,
                "short-cone discovery failed before mutation: " + cone.evidenceError
            );
        }
        String coneContractError = shortConeEvidenceMismatch(
            cone,
            declaredConeCellCount,
            declaredConeDepth,
            declaredConeCells
        );
        if (coneContractError != null) {
            return TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNet.getName(),
                sourceIsBroadControl,
                coneContractError
            );
        }
        if (placementTargets.size() < cone.cellCount()) {
            return TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNet.getName(),
                sourceIsBroadControl,
                "short-cone replication plan does not provide placement targets for every cone cell"
            );
        }
        String evidenceError = null;
        Map<String, Cell> cloneBySource = new LinkedHashMap<>();
        Map<String, String> cloneMapping = new LinkedHashMap<>();
        List<String> changedCells = new ArrayList<>();
        List<Map<String, Object>> propertyProofs = new ArrayList<>();
        List<Map<String, Object>> replicaPlacements = new ArrayList<>();
        for (Cell coneCell : cone.topologicalCells()) {
            PlacementTarget target = placementResolver.resolve(
                coneCell.getName(),
                cone.topologicalIndex(coneCell.getName())
            );
            if (target == null || !target.isUsableFor(design, onlyUseEmptySites)) {
                return TacticMutationResult.incompleteEvidence(
                    design,
                    replicationType,
                    sourceNet.getName(),
                    sourceIsBroadControl,
                    "short-cone replica placement target is unavailable or occupied for "
                        + coneCell.getName()
                );
            }
            String init = lutInit(coneCell);
            Map<String, String> sourceMapping = logicalPinMapping(coneCell);
            if (init == null || init.isEmpty() || sourceMapping.isEmpty()) {
                return TacticMutationResult.incompleteEvidence(
                    design,
                    replicationType,
                    sourceNet.getName(),
                    sourceIsBroadControl,
                    "short-cone LUT property or pin-mapping evidence is unavailable for "
                        + coneCell.getName()
                );
            }
            String cloneName = coneCell.getName() + "_cone_rep0";
            if (design.getCell(cloneName) != null) {
                return TacticMutationResult.incompleteEvidence(
                    design,
                    replicationType,
                    sourceNet.getName(),
                    sourceIsBroadControl,
                    "short-cone replica cell already exists before mutation: " + cloneName
                );
            }
            Cell cloneCell;
            try {
                cloneCell = design.createAndPlaceCell(
                    coneCell.getParentCell(),
                    cloneName,
                    Unisim.valueOf(coneCell.getType()),
                    target.resolveSite(design),
                    target.resolveBel(design)
                );
            } catch (RuntimeException exc) {
                return TacticMutationResult.incompleteEvidence(
                    design,
                    replicationType,
                    sourceNet.getName(),
                    sourceIsBroadControl,
                    "short-cone replica creation failed for "
                        + coneCell.getName()
                        + ": "
                        + exc.getMessage()
                );
            }
            cloneCell.addProperty("INIT", init);
            for (Map.Entry<String, String> entry : coneCell.getPinMappingsP2L().entrySet()) {
                cloneCell.addPinMapping(entry.getKey(), entry.getValue());
            }
            Map<String, String> replicaMapping = logicalPinMapping(cloneCell);
            if (!sourceMapping.equals(replicaMapping)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "short-cone replica physical-to-logical pin mapping does not match source: "
                        + cloneCell.getName()
                );
            }
            cloneBySource.put(coneCell.getName(), cloneCell);
            cloneMapping.put(coneCell.getName(), cloneCell.getName());
            changedCells.add(cloneCell.getName());
            Map<String, Object> replicaPlacement = target.toMap(
                "cone_cell_" + cone.topologicalIndex(coneCell.getName())
            );
            replicaPlacement.put("replica_cell", cloneCell.getName());
            replicaPlacements.add(replicaPlacement);
            propertyProofs.add(shortConeCellPropertyProof(
                coneCell,
                cloneCell,
                init,
                sourceMapping,
                replicaMapping
            ));
        }
        List<Map<String, Object>> preservedBoundaryPins = new ArrayList<>();
        List<String> changedNets = new ArrayList<>();
        changedNets.add(sourceNet.getName());
        for (Map.Entry<String, String> entry : cone.boundaryInputNetByPin.entrySet()) {
            String sourcePin = entry.getKey();
            LogicalPin pin = LogicalPin.from(sourcePin);
            if (pin == null) {
                continue;
            }
            String netName = entry.getValue();
            Net boundaryNet = netName == null ? null : design.getNet(netName);
            if (boundaryNet == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "short-cone boundary input net is unavailable: " + sourcePin
                );
                continue;
            }
            String unsafeBoundaryReason = unsafeShortConeBoundaryNetReason(
                boundaryNet,
                sourcePin
            );
            if (unsafeBoundaryReason != null) {
                return TacticMutationResult.incompleteEvidence(
                    design,
                    replicationType,
                    sourceNet.getName(),
                    sourceIsBroadControl,
                    unsafeBoundaryReason
                );
            }
            Cell cloneCell = cloneBySource.get(pin.cellName);
            if (cloneCell == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "short-cone boundary input clone cell is unavailable: " + sourcePin
                );
                continue;
            }
            ECOTools.connectNet(design, cloneCell, pin.pinName, boundaryNet);
            changedNets.add(boundaryNet.getName());
            preservedBoundaryPins.add(boundaryPin(
                pin.cellName + "/" + pin.pinName,
                cloneCell.getName() + "/" + pin.pinName,
                null,
                boundaryNet.getName()
            ));
        }
        Map<String, String> internalNetMapping = new LinkedHashMap<>();
        for (Map.Entry<String, List<ShortConeEdge>> entry : cone.edgesByNet().entrySet()) {
            ShortConeEdge firstEdge = entry.getValue().get(0);
            Cell sourceClone = cloneBySource.get(firstEdge.sourceCellName);
            if (sourceClone == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "short-cone internal source clone is unavailable for net " + entry.getKey()
                );
                continue;
            }
            Net replicaInternalNet = design.createNet(
                sourceClone.getName() + "/cone_internal_" + internalNetMapping.size()
            );
            ECOTools.connectNet(design, sourceClone, firstEdge.sourcePinName, replicaInternalNet);
            internalNetMapping.put(entry.getKey(), replicaInternalNet.getName());
            changedNets.add(replicaInternalNet.getName());
            for (ShortConeEdge edge : entry.getValue()) {
                Cell sinkClone = cloneBySource.get(edge.sinkCellName);
                if (sinkClone == null) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "short-cone internal sink clone is unavailable for "
                            + edge.sinkCellName
                    );
                    continue;
                }
                ECOTools.connectNet(design, sinkClone, edge.sinkPinName, replicaInternalNet);
            }
        }
        Cell rootClone = cloneBySource.get(sourceCell.getName());
        if (rootClone == null) {
            return TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNet.getName(),
                sourceIsBroadControl,
                "short-cone root replica cell is unavailable after clone creation"
            );
        }
        Net replicaNet = design.createNet(rootClone.getName() + "/fanout_net");
        ECOTools.connectNet(design, rootClone, "O", replicaNet);
        changedNets.add(replicaNet.getName());

        sinkGroupMover.move(design, sinkGroups, "replica_0", replicaNet.getName());
        Map<String, String> driverByGroup = new LinkedHashMap<>();
        driverByGroup.put("original", driverPin);
        driverByGroup.put("replica_0", rootClone.getName() + "/O");
        PostMutationEvidence evidence = postMutationEvidenceForDrivers(
            design,
            recoveredOriginalSinks,
            driverByGroup,
            clusterPolicy,
            evidenceError
        );
        Map<String, Object> proof = Map.of(
            "short_cone_clone",
            shortConeCloneProof(
                cone,
                cloneMapping,
                internalNetMapping,
                propertyProofs,
                replicaPlacements,
                evidence.sinkRepartition
            )
        );
        return new TacticMutationResult(
            design,
            replicationType,
            "short_cone_clone_v1",
            sourceNet.getName(),
            sourceCell.getType(),
            sourcePhysicalDriverPin(sourceNet),
            sourceIsBroadControl,
            changedCells,
            List.of(rootClone.getName()),
            List.of(replicaNet.getName()),
            uniqueStrings(changedNets),
            evidence.originalSinks,
            evidence.sinkPartition,
            evidence.sinkRepartition,
            evidence.preservedBoundaryPins.isEmpty()
                ? preservedBoundaryPins
                : evidence.preservedBoundaryPins,
            proof,
            "short_cone_clone",
            evidence.evidenceError
        );
    }

    public static ShortConeModel discoverShortCone(
        Design design,
        Cell rootCell,
        Net rootOutputNet,
        int maxConeCells,
        int maxConeDepth
    ) {
        return ShortConeBuilder.discover(
            design,
            rootCell,
            rootOutputNet,
            maxConeCells,
            maxConeDepth
        );
    }

    public static String shortConeEvidenceMismatch(
        ShortConeModel cone,
        int declaredConeCellCount,
        int declaredConeDepth,
        List<String> declaredConeCells
    ) {
        if (cone.cellCount() != declaredConeCellCount) {
            return "short-cone discovered cone_cell_count does not match plan";
        }
        if (cone.depth != declaredConeDepth) {
            return "short-cone discovered cone_depth does not match plan";
        }
        if (!declaredConeCells.isEmpty()
            && !new java.util.LinkedHashSet<>(declaredConeCells)
                .equals(new java.util.LinkedHashSet<>(cone.cellNames()))) {
            return "short-cone discovered cone_cells do not match plan";
        }
        return null;
    }

    public static String unsafeShortConeBoundaryNetReason(Net boundaryNet, String sourcePin) {
        if (boundaryNet == null) {
            return "short-cone boundary input net is unavailable: " + sourcePin;
        }
        int fanout = -1;
        int sinkPinCount = -1;
        try {
            fanout = boundaryNet.getFanOut();
        } catch (RuntimeException ignored) {
            fanout = -1;
        }
        try {
            sinkPinCount = boundaryNet.getSinkPins().size();
        } catch (RuntimeException ignored) {
            sinkPinCount = -1;
        }
        return unsafeShortConeBoundaryNetReasonFromFacts(
            sourcePin,
            boundaryNet.getName(),
            boundaryNet.isStaticNet(),
            boundaryNet.isClockNet(),
            routeFixed(boundaryNet),
            fanout,
            sinkPinCount
        );
    }

    public static String unsafeShortConeBoundaryNetReasonFromFacts(
        String sourcePin,
        String boundaryNetName,
        boolean staticNet,
        boolean clockNet,
        boolean fixedRoute,
        int fanout,
        int sinkPinCount
    ) {
        String safeSourcePin = sourcePin == null ? "" : sourcePin;
        String safeNetName = boundaryNetName == null ? "" : boundaryNetName;
        if (safeNetName.isEmpty()) {
            return "short-cone boundary input net is unavailable: " + safeSourcePin;
        }
        if (staticNet || staticLike(safeNetName)) {
            return "short-cone boundary input net is static/static-like: "
                + safeSourcePin
                + " net="
                + safeNetName;
        }
        if (clockNet || clockLike(safeNetName)) {
            return "short-cone boundary input net is clock/clock-like: "
                + safeSourcePin
                + " net="
                + safeNetName;
        }
        if (fixedRoute) {
            return "short-cone boundary input net has fixed routing: "
                + safeSourcePin
                + " net="
                + safeNetName;
        }
        if (controlLike(safeNetName)) {
            String broadEvidence = "";
            if (
                sinkPinCount > CONTROL_SCOPE_MAX_PHYSICAL_SINK_PINS
                    || fanout > CONTROL_SCOPE_MAX_PHYSICAL_SINK_PINS
            ) {
                broadEvidence = " fanout="
                    + fanout
                    + " sink_site_pin_count="
                    + sinkPinCount;
            }
            return "short-cone boundary input net is control-like: "
                + safeSourcePin
                + " net="
                + safeNetName
                + broadEvidence;
        }
        return null;
    }

    public static Map<String, Object> shortConeCellPropertyProof(
        Cell sourceCell,
        Cell replicaCell,
        String init,
        Map<String, String> logicalPinMapping,
        Map<String, String> replicaLogicalPinMapping
    ) {
        Map<String, Object> properties = new LinkedHashMap<>();
        properties.put("INIT", init);
        properties.put("logical_pin_mapping", logicalPinMapping);
        properties.put("replica_logical_pin_mapping", replicaLogicalPinMapping);
        Map<String, Object> propertyProof = new LinkedHashMap<>();
        propertyProof.put("source_cell", sourceCell.getName());
        propertyProof.put("replica_cell", replicaCell.getName());
        propertyProof.put("primitive_type", sourceCell.getType());
        propertyProof.put("properties", properties);
        return propertyProof;
    }

    public static Map<String, Object> shortConeCloneProof(
        ShortConeModel cone,
        Map<String, String> cloneMapping,
        Map<String, String> internalNetMapping,
        List<Map<String, Object>> propertyProofs,
        List<Map<String, Object>> replicaPlacements,
        Map<String, List<String>> outputSinkReassignment
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("bounded_cone_root", cone.rootCellName);
        proof.put("cone_cells", cone.cellNames());
        proof.put("cone_nets", cone.coneNetNames());
        proof.put("acyclic_topological_order", cone.topologicalCellNames());
        proof.put("cone_depth", cone.depth);
        proof.put("internal_connectivity", cone.internalConnectivity());
        proof.put("internal_net_mapping", internalNetMapping);
        proof.put("cell_property_preservation", propertyProofs);
        proof.put("cone_boundary_inputs", new ArrayList<>(cone.boundaryInputNetByPin.keySet()));
        proof.put("boundary_input_nets", cone.boundaryInputNetByPin);
        proof.put("clone_mapping", cloneMapping);
        proof.put("replica_placements", replicaPlacements);
        proof.put("selected_sink_reassignment", outputSinkReassignment);
        return proof;
    }
}
