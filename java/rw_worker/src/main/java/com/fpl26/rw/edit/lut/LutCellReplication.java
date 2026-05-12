package com.fpl26.rw.edit.lut;

import com.fpl26.rw.edit.PostMutationEvidence;
import com.fpl26.rw.edit.ReplicationModels.LogicalPin;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.fpl26.rw.edit.ReplicationModels.TacticMutationResult;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.design.Unisim;
import com.xilinx.rapidwright.eco.ECOTools;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.BoundaryEvidence.boundaryPin;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.PostMutationEvidence.firstEvidenceError;
import static com.fpl26.rw.edit.PostMutationEvidence.postMutationEvidenceForDrivers;

public final class LutCellReplication {
    private LutCellReplication() {
    }

    @FunctionalInterface
    public interface SinkGroupMover {
        void move(Design design, List<SinkGroup> sinkGroups, String groupId, String targetNetName);
    }

    public static TacticMutationResult applyLutCellReplication(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        String replicationType,
        String driverPin,
        int selectedReplicaCount,
        List<SinkGroup> sinkGroups,
        List<PlacementTarget> placementTargets,
        String clusterPolicy,
        boolean onlyUseEmptySites,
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
        String init = lutInit(sourceCell);
        if (init == null || init.isEmpty()) {
            return TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNet.getName(),
                sourceIsBroadControl,
                "LUT source INIT property is unavailable"
            );
        }
        if (placementTargets.size() < selectedReplicaCount) {
            return TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNet.getName(),
                sourceIsBroadControl,
                "LUT replication plan does not provide enough placement targets"
            );
        }
        List<String> replicaCells = new ArrayList<>();
        List<String> replicaNets = new ArrayList<>();
        List<Map<String, Object>> preservedBoundaryPins = new ArrayList<>();
        List<Map<String, Object>> replicaPlacements = new ArrayList<>();
        Map<String, String> logicalPinMapping = logicalPinMapping(sourceCell);
        if (logicalPinMapping.isEmpty()) {
            return TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNet.getName(),
                sourceIsBroadControl,
                "LUT source physical-to-logical pin mapping is unavailable"
            );
        }
        Map<String, Object> replicaLogicalPinMapping = new LinkedHashMap<>();
        List<String> boundaryInputPins = connectedLutInputPins(design, sourceCell);
        String outputPin = "O";
        String evidenceError = null;
        for (int index = 0; index < selectedReplicaCount; index++) {
            PlacementTarget target = placementTargets.get(index);
            if (!target.isUsableFor(design, onlyUseEmptySites)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "LUT replica placement target is unavailable or occupied: " + target.site
                );
                continue;
            }
            Cell replicaCell;
            try {
                replicaCell = design.createAndPlaceCell(
                    sourceCell.getParentCell(),
                    sourceCell.getName() + "_rep" + index,
                    Unisim.valueOf(sourceCell.getType()),
                    target.resolveSite(design),
                    target.resolveBel(design)
                );
            } catch (RuntimeException exc) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "LUT replica creation failed: " + exc.getMessage()
                );
                continue;
            }
            replicaCell.addProperty("INIT", init);
            for (Map.Entry<String, String> entry : sourceCell.getPinMappingsP2L().entrySet()) {
                replicaCell.addPinMapping(entry.getKey(), entry.getValue());
            }
            Map<String, String> copiedReplicaMapping = logicalPinMapping(replicaCell);
            if (!logicalPinMapping.equals(copiedReplicaMapping)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "LUT replica physical-to-logical pin mapping does not match source: "
                        + replicaCell.getName()
                );
            }
            replicaLogicalPinMapping.put("replica_" + index, copiedReplicaMapping);
            replicaCells.add(replicaCell.getName());
            replicaPlacements.add(target.toMap("replica_" + index));
            for (String sourcePin : boundaryInputPins) {
                LogicalPin pin = LogicalPin.from(sourcePin);
                if (pin == null) {
                    continue;
                }
                String netName = connectedNetNameStrict(design, sourceCell.getName(), pin.pinName);
                Net boundaryNet = netName == null ? null : design.getNet(netName);
                if (boundaryNet == null) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "LUT boundary input net is unavailable: " + sourcePin
                    );
                    continue;
                }
                ECOTools.connectNet(design, replicaCell, pin.pinName, boundaryNet);
                preservedBoundaryPins.add(boundaryPin(
                    sourceCell.getName() + "/" + pin.pinName,
                    replicaCell.getName() + "/" + pin.pinName,
                    null,
                    boundaryNet.getName()
                ));
            }
            Net replicaNet = design.createNet(replicaCell.getName() + "/fanout_net");
            ECOTools.connectNet(design, replicaCell, outputPin, replicaNet);
            replicaNets.add(replicaNet.getName());
        }
        Map<String, String> driverByGroup = new LinkedHashMap<>();
        driverByGroup.put("original", driverPin);
        for (int index = 0; index < replicaCells.size(); index++) {
            driverByGroup.put("replica_" + index, replicaCells.get(index) + "/" + outputPin);
            sinkGroupMover.move(design, sinkGroups, "replica_" + index, replicaNets.get(index));
        }
        PostMutationEvidence evidence = postMutationEvidenceForDrivers(
            design,
            recoveredOriginalSinks,
            driverByGroup,
            clusterPolicy,
            evidenceError
        );
        Map<String, Object> proof = Map.of(
            "lut_cell_clone",
            lutCellCloneProof(
                sourceCell,
                init,
                logicalPinMapping,
                replicaLogicalPinMapping,
                boundaryInputPins,
                evidence.sinkRepartition,
                replicaPlacements
            )
        );
        List<String> changedNets = new ArrayList<>();
        changedNets.add(sourceNet.getName());
        changedNets.addAll(replicaNets);
        return new TacticMutationResult(
            design,
            replicationType,
            "lut_cell_clone_v1",
            sourceNet.getName(),
            sourceCell.getType(),
            sourcePhysicalDriverPin(sourceNet),
            sourceIsBroadControl,
            replicaCells,
            replicaCells,
            replicaNets,
            uniqueStrings(changedNets),
            evidence.originalSinks,
            evidence.sinkPartition,
            evidence.sinkRepartition,
            evidence.preservedBoundaryPins.isEmpty()
                ? preservedBoundaryPins
                : evidence.preservedBoundaryPins,
            proof,
            "lut_clone",
            evidence.evidenceError
        );
    }

    public static boolean isSupportedLutCell(Cell cell) {
        if (cell == null || cell.getType() == null) {
            return false;
        }
        String type = cell.getType().toUpperCase(Locale.ROOT);
        return type.matches("LUT[1-6]");
    }

    public static String lutInit(Cell cell) {
        String init = cell.getPropertyValueString("INIT");
        return init == null || init.isEmpty() ? null : init;
    }

    public static Map<String, String> logicalPinMapping(Cell sourceCell) {
        Map<String, String> mapping = new LinkedHashMap<>();
        if (sourceCell == null) {
            return mapping;
        }
        mapping.putAll(sourceCell.getPinMappingsP2L());
        return mapping;
    }

    public static List<String> connectedLutInputPins(Design design, Cell sourceCell) {
        if (design == null || sourceCell == null) {
            return List.of();
        }
        List<String> pins = new ArrayList<>();
        for (String pinName : connectedLutInputPinNames(design, sourceCell)) {
            pins.add(sourceCell.getName() + "/" + pinName);
        }
        return uniqueStrings(pins);
    }

    public static List<String> connectedLutInputPinNames(Design design, Cell sourceCell) {
        if (design == null || sourceCell == null) {
            return List.of();
        }
        List<String> pins = new ArrayList<>();
        for (String pinName : lutInputPinNames()) {
            String netName = connectedNetNameStrict(design, sourceCell.getName(), pinName);
            if (netName != null) {
                pins.add(pinName);
            }
        }
        return uniqueStrings(pins);
    }

    public static List<String> lutInputPinNames() {
        return List.of("I0", "I1", "I2", "I3", "I4", "I5", "A", "B", "C", "D", "E", "F");
    }

    public static Map<String, Object> lutCellCloneProof(
        Cell sourceCell,
        String init,
        Map<String, String> logicalPinMapping,
        Map<String, Object> replicaLogicalPinMapping,
        List<String> boundaryInputPins,
        Map<String, List<String>> outputSinkReassignment,
        List<Map<String, Object>> replicaPlacements
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("primitive_type", sourceCell.getType());
        proof.put("init", init);
        proof.put("logical_pin_mapping", logicalPinMapping);
        proof.put("replica_logical_pin_mapping", replicaLogicalPinMapping);
        proof.put("boundary_input_pins", boundaryInputPins);
        proof.put("output_sink_reassignment", outputSinkReassignment);
        proof.put("replica_placements", replicaPlacements);
        return proof;
    }

    public static String sourcePhysicalDriverPin(Net sourceNet) {
        SitePinInst source = sourceNet == null ? null : sourceNet.getSource();
        return source == null ? null : source.getName();
    }

    public static List<String> uniqueStrings(Collection<String> values) {
        List<String> unique = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || seen.contains(value)) {
                continue;
            }
            seen.add(value);
            unique.add(value);
        }
        return unique;
    }
}
