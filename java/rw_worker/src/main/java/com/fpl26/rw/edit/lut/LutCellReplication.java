package com.fpl26.rw.edit.lut;

import com.fpl26.rw.edit.PostMutationEvidence;
import com.fpl26.rw.edit.PlacementSearch;
import com.fpl26.rw.edit.ReplicationModels.LogicalPin;
import com.fpl26.rw.edit.ReplicationModels.PinNetEvidence;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.fpl26.rw.edit.ReplicationModels.TacticMutationResult;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.design.Unisim;
import com.xilinx.rapidwright.edif.EDIFCell;
import com.xilinx.rapidwright.edif.EDIFCellInst;
import com.xilinx.rapidwright.edif.EDIFNet;
import com.xilinx.rapidwright.edif.EDIFPortInst;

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
import static com.fpl26.rw.edit.PostMutationEvidence.pinNetEvidence;
import static com.fpl26.rw.edit.lut.LutBoundaryPlanner.lutBoundaryEvidence;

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
        Map<String, Object> plannerScoreComponents,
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
        String outputPin = sourceOutputPinName(driverPin, sourceCell.getName());
        String evidenceError = null;
        String sourceOutputNet = connectedNetNameStrict(design, sourceCell.getName(), outputPin);
        if (!sourceNet.getName().equals(sourceOutputNet)) {
            evidenceError = firstEvidenceError(
                evidenceError,
                "LUT source output pin does not drive selected source net: "
                    + sourceCell.getName()
                    + "/"
                    + outputPin
            );
        }
        List<Map<String, Object>> actualReplicas = new ArrayList<>();
        for (int index = 0; index < selectedReplicaCount; index++) {
            PlacementTarget target = placementTargets.get(index);
            String placementLegalityRejection =
                PlacementSearch.placementTargetLegalityRejectionReason(
                    design,
                    sourceCell,
                    target,
                    onlyUseEmptySites
                );
            if (!placementLegalityRejection.isEmpty()) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "LUT replica placement target is unavailable or occupied: "
                        + target.site
                        + " "
                        + placementLegalityRejection
                );
                continue;
            }
            if (!PlacementSearch.lutBelSupportsSourcePinMappings(design, sourceCell, target)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "LUT replica placement target does not support source pin mapping: "
                        + target.site
                        + "/"
                        + target.bel
                );
                continue;
            }
            if (!PlacementSearch.lutOutputSitePinAvailable(design, sourceCell, target)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "LUT replica placement target output site pin is unavailable: "
                        + target.site
                        + "/"
                        + target.bel
                );
                continue;
            }
            Cell replicaCell;
            try {
                replicaCell = design.createAndPlaceCell(
                    sourceEdifParentCell(sourceCell),
                    uniqueCellName(design, sourceCell.getName() + "_controlled_lut_clone_" + index),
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
            if (!logicalPinMappingPreservesSource(logicalPinMapping, copiedReplicaMapping)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "LUT replica physical-to-logical pin mapping does not match source: "
                        + replicaCell.getName()
                );
            }
            replicaLogicalPinMapping.put("replica_" + index, copiedReplicaMapping);
            replicaCells.add(replicaCell.getName());
            replicaPlacements.add(actualPlacementMap("replica_" + index, replicaCell));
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
                try {
                    connectLutBoundaryPin(design, sourceCell, replicaCell, pin.pinName, boundaryNet);
                } catch (RuntimeException exc) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "post_apply_boundary_net_mismatch: LUT boundary connect failed for "
                            + replicaCell.getName()
                            + "/"
                            + pin.pinName
                            + ": "
                            + exc.getMessage()
                    );
                    continue;
                }
                if (!pinNetEvidence(design, sourceCell.getName(), pin.pinName).sameNet(
                        pinNetEvidence(design, replicaCell.getName(), pin.pinName)
                    )) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "post_apply_boundary_net_mismatch: LUT replica boundary pin is not proven on the source net: "
                            + replicaCell.getName()
                            + "/"
                            + pin.pinName
                    );
                }
                preservedBoundaryPins.add(boundaryPin(
                    sourceCell.getName() + "/" + pin.pinName,
                    replicaCell.getName() + "/" + pin.pinName,
                    null,
                    boundaryNet.getName()
                ));
            }
            Net replicaNet = null;
            try {
                replicaNet = design.createNet(replicaOutputNetName(design, sourceCell, replicaCell));
                connectLutOutputPin(replicaCell, outputPin, replicaNet);
            } catch (RuntimeException exc) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_replica_q_net_mismatch: LUT output net creation/connect failed for "
                        + replicaCell.getName()
                        + "/"
                        + outputPin
                        + ": "
                        + exc.getMessage()
                );
            }
            if (replicaNet == null) {
                continue;
            }
            String actualReplicaOutputNet = connectedNetNameStrict(
                design,
                replicaCell.getName(),
                outputPin
            );
            if (!replicaNet.getName().equals(actualReplicaOutputNet)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_replica_q_net_mismatch: LUT replica output net does not match replica map for "
                        + replicaCell.getName()
                );
            }
            replicaNets.add(replicaNet.getName());
            actualReplicas.add(actualReplicaProof(
                "replica_" + index,
                replicaCell,
                outputPin,
                replicaNet.getName(),
                init,
                copiedReplicaMapping
            ));
        }
        Map<String, String> driverByGroup = new LinkedHashMap<>();
        driverByGroup.put("original", driverPin);
        if (replicaCells.size() != replicaNets.size()) {
            evidenceError = firstEvidenceError(
                evidenceError,
                "post_apply_replica_q_net_mismatch: LUT replica cell/net count mismatch before sink reassignment"
            );
        }
        int movableReplicaCount = Math.min(replicaCells.size(), replicaNets.size());
        for (int index = 0; index < movableReplicaCount; index++) {
            driverByGroup.put("replica_" + index, replicaCells.get(index) + "/" + outputPin);
            try {
                sinkGroupMover.move(design, sinkGroups, "replica_" + index, replicaNets.get(index));
            } catch (RuntimeException exc) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_lut_sink_site_route_failed: LUT sink group move failed for replica_"
                        + index
                        + " to "
                        + replicaNets.get(index)
                        + ": "
                        + exc.getMessage()
                );
            }
        }
        PostMutationEvidence evidence = postMutationEvidenceForDrivers(
            design,
            recoveredOriginalSinks,
            driverByGroup,
            clusterPolicy,
            evidenceError
        );
        evidenceError = firstEvidenceError(
            evidence.evidenceError,
            plannedSinkPartitionMismatch(sinkGroups, evidence.sinkPartition)
        );
        if (evidenceError != null && evidence.evidenceError == null) {
            evidence = postMutationEvidenceForDrivers(
                design,
                recoveredOriginalSinks,
                driverByGroup,
                clusterPolicy,
                evidenceError
            );
        }
        List<String> changedNets = new ArrayList<>();
        changedNets.add(sourceNet.getName());
        changedNets.addAll(replicaNets);
        changedNets.addAll(boundaryNetNames(preservedBoundaryPins));
        changedNets = uniqueStrings(changedNets);
        List<Map<String, Object>> boundaryInputNetEvidence = boundaryInputNetEvidence(
            design,
            sourceCell,
            placementTargets.isEmpty() ? null : placementTargets.get(0)
        );
        Map<String, Object> changedObjects = changedObjects(
            replicaCells,
            changedNets,
            replicaPlacements
        );
        Map<String, Object> proof = Map.of(
            "lut_cell_clone",
            lutCellCloneProof(
                sourceCell,
                sourceNet,
                driverPin,
                init,
                logicalPinMapping,
                replicaLogicalPinMapping,
                boundaryInputPins,
                boundaryInputNetEvidence,
                plannedReplicas(placementTargets, selectedReplicaCount),
                actualReplicas,
                evidence.sinkRepartition,
                groupedSinkProofs(evidence.sinkPartition),
                changedObjects,
                scalarScoreComponents(plannerScoreComponents),
                replicaPlacements
            )
        );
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
            changedNets,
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

    public static boolean logicalPinMappingPreservesSource(
        Map<String, String> sourceMapping,
        Map<String, String> replicaMapping
    ) {
        if (sourceMapping == null || sourceMapping.isEmpty() || replicaMapping == null) {
            return false;
        }
        for (Map.Entry<String, String> entry : sourceMapping.entrySet()) {
            String sourcePhysicalPin = entry.getKey();
            String sourceLogicalPin = entry.getValue();
            if (sourcePhysicalPin == null || sourcePhysicalPin.isEmpty()) {
                return false;
            }
            if (!sourceLogicalPin.equals(replicaMapping.get(sourcePhysicalPin))) {
                return false;
            }
        }
        return true;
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
        Net sourceNet,
        String sourceDriverPin,
        String init,
        Map<String, String> logicalPinMapping,
        Map<String, Object> replicaLogicalPinMapping,
        List<String> boundaryInputPins,
        List<Map<String, Object>> boundaryInputNetEvidence,
        List<Map<String, Object>> plannedReplicas,
        List<Map<String, Object>> actualReplicas,
        Map<String, List<String>> outputSinkReassignment,
        List<Map<String, Object>> groupedSinkProofs,
        Map<String, Object> changedObjects,
        Map<String, Object> topologyScoreComponents,
        List<Map<String, Object>> replicaPlacements
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("primitive_type", sourceCell.getType());
        proof.put("init", init);
        proof.put("source_lut", sourceLutProof(
            sourceCell,
            sourceNet,
            sourceDriverPin,
            init,
            logicalPinMapping
        ));
        proof.put("logical_pin_mapping", logicalPinMapping);
        proof.put("replica_logical_pin_mapping", replicaLogicalPinMapping);
        proof.put("boundary_input_pins", boundaryInputPins);
        proof.put("connected_input_pins", boundaryInputPins);
        proof.put("boundary_input_net_evidence", boundaryInputNetEvidence);
        proof.put("planned_replicas", plannedReplicas);
        proof.put("actual_replicas", actualReplicas);
        proof.put("output_sink_reassignment", outputSinkReassignment);
        proof.put("grouped_sink_proofs", groupedSinkProofs);
        proof.put("changed_objects", changedObjects);
        proof.put("topology_score_components", topologyScoreComponents);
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

    private static String sourceOutputPinName(String driverPin, String sourceCellName) {
        LogicalPin pin = LogicalPin.from(driverPin);
        if (pin != null && pin.cellName.equals(sourceCellName) && !pin.pinName.isEmpty()) {
            return pin.pinName;
        }
        return "O";
    }

    private static EDIFCell sourceEdifParentCell(Cell cell) {
        if (cell != null && cell.getEDIFCellInst() != null) {
            EDIFCell parent = cell.getEDIFCellInst().getParentCell();
            if (parent != null) {
                return parent;
            }
        }
        return cell == null ? null : cell.getParentCell();
    }

    public static String replicaOutputNetName(Design design, Cell sourceCell, Cell replicaCell) {
        String localName = "controlled_lut_fanout";
        if (replicaCell != null) {
            localName = leafLogicalNetName(replicaCell.getName()) + "_fanout_net";
        }
        if (
            sourceCell != null
                && sourceCell.getEDIFCellInst() != null
                && replicaCell != null
                && replicaCell.getEDIFCellInst() != null
        ) {
            localName = sourceCell.getEDIFCellInst().getName()
                + "_controlled_lut_fanout_"
                + replicaCell.getEDIFCellInst().getName();
        }
        return siblingLogicalNetName(
            design,
            sourceCell == null ? replicaCell : sourceCell,
            localName
        );
    }

    public static String siblingLogicalNetName(Design design, Cell hierarchyCell, String localName) {
        String safeLocalName = leafLogicalNetName(localName);
        String parentPrefix = "";
        if (
            hierarchyCell != null
                && hierarchyCell.getEDIFHierCellInst() != null
                && hierarchyCell.getEDIFHierCellInst().getParent() != null
        ) {
            parentPrefix = hierarchyCell
                .getEDIFHierCellInst()
                .getParent()
                .getFullHierarchicalInstName();
        }
        String baseName = parentPrefix == null || parentPrefix.isEmpty()
            ? safeLocalName
            : parentPrefix + "/" + safeLocalName;
        return uniqueNetName(design, baseName);
    }

    private static String leafLogicalNetName(String localName) {
        if (localName == null || localName.isEmpty()) {
            return "replica_net";
        }
        return localName.replace('/', '_').replace('\\', '_');
    }

    private static String uniqueCellName(Design design, String baseName) {
        String candidate = baseName;
        int suffix = 0;
        while (design.getCell(candidate) != null) {
            suffix++;
            candidate = baseName + "_" + suffix;
        }
        return candidate;
    }

    private static String uniqueNetName(Design design, String baseName) {
        String candidate = baseName;
        int suffix = 0;
        while (design.getNet(candidate) != null) {
            suffix++;
            candidate = baseName + "_" + suffix;
        }
        return candidate;
    }

    private static Map<String, Object> sourceLutProof(
        Cell sourceCell,
        Net sourceNet,
        String sourceDriverPin,
        String init,
        Map<String, String> logicalPinMapping
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("cell", sourceCell.getName());
        proof.put("primitive_type", sourceCell.getType());
        proof.put("site", sourceCell.getSiteName());
        proof.put("bel", sourceCell.getBELName());
        proof.put("output_pin", sourceDriverPin);
        proof.put("output_net", sourceNet.getName());
        proof.put("init", init);
        proof.put("logical_pin_mapping", logicalPinMapping);
        return proof;
    }

    private static void connectLutBoundaryPin(
        Design design,
        Cell sourceCell,
        Cell replicaCell,
        String logicalPinName,
        Net boundaryNet
    ) {
        PinNetEvidence sourceEvidence = pinNetEvidence(
            design,
            sourceCell.getName(),
            logicalPinName
        );
        EDIFNet logicalNet = sourceEvidence.logicalNet;
        if (logicalNet == null) {
            throw new IllegalStateException(
                "source logical net is unavailable for "
                    + sourceCell.getName()
                    + "/"
                    + logicalPinName
            );
        }
        EDIFCellInst replicaInst = replicaCell.getEDIFCellInst();
        if (replicaInst == null) {
            throw new IllegalStateException(
                "replica EDIF instance is unavailable for " + replicaCell.getName()
            );
        }
        EDIFPortInst replicaPort = replicaInst.getPortInst(logicalPinName);
        if (replicaPort == null) {
            logicalNet.createPortInst(logicalPinName, replicaInst);
        } else {
            EDIFNet replicaLogicalNet = replicaPort.getNet();
            if (replicaLogicalNet == null) {
                replicaLogicalNet = replicaPort.getInternalNet();
            }
            if (replicaLogicalNet == null) {
                logicalNet.addPortInst(replicaPort);
            } else if (replicaLogicalNet != logicalNet && !replicaLogicalNet.equals(logicalNet)) {
                throw new IllegalStateException(
                    "replica input pin is already connected to a different logical net: "
                        + replicaCell.getName()
                        + "/"
                        + logicalPinName
                );
            }
        }
        boundaryNet.connect(replicaCell, logicalPinName);
    }

    public static void connectLutOutputPin(
        Cell replicaCell,
        String logicalPinName,
        Net replicaNet
    ) {
        EDIFNet logicalNet = replicaNet.getLogicalNet();
        if (logicalNet == null && replicaNet.getLogicalHierNet() != null) {
            logicalNet = replicaNet.getLogicalHierNet().getNet();
        }
        if (logicalNet == null) {
            throw new IllegalStateException(
                "replica output net has no logical net: " + replicaNet.getName()
            );
        }
        EDIFCellInst replicaInst = replicaCell.getEDIFCellInst();
        if (replicaInst == null) {
            throw new IllegalStateException(
                "replica EDIF instance is unavailable for " + replicaCell.getName()
            );
        }
        EDIFPortInst outputPort = replicaInst.getPortInst(logicalPinName);
        if (outputPort == null) {
            logicalNet.createPortInst(logicalPinName, replicaInst);
        } else {
            EDIFNet outputLogicalNet = outputPort.getNet();
            if (outputLogicalNet == null) {
                outputLogicalNet = outputPort.getInternalNet();
            }
            if (outputLogicalNet == null) {
                logicalNet.addPortInst(outputPort);
            } else if (outputLogicalNet != logicalNet && !outputLogicalNet.equals(logicalNet)) {
                throw new IllegalStateException(
                    "replica output pin is already connected to a different logical net: "
                        + replicaCell.getName()
                        + "/"
                        + logicalPinName
                );
            }
        }
        String sitePinName = replicaCell.getCorrespondingSitePinName(logicalPinName);
        if (sitePinName == null || sitePinName.isEmpty()) {
            throw new IllegalStateException(
                "replica output has no corresponding site pin: "
                    + replicaCell.getName()
                    + "/"
                    + logicalPinName
            );
        }
        SiteInst siteInst = replicaCell.getSiteInst();
        if (siteInst == null) {
            throw new IllegalStateException(
                "replica output cell has no SiteInst: " + replicaCell.getName()
            );
        }
        SitePinInst sitePin = siteInst.getSitePinInst(sitePinName);
        if (sitePin == null) {
            sitePin = replicaNet.createPin(sitePinName, siteInst);
        } else if (sitePin.getNet() == null) {
            replicaNet.addPin(sitePin);
        } else if (!sitePin.getNet().equals(replicaNet)) {
            throw new IllegalStateException(
                "replica output site pin is already connected to net: "
                    + sitePin.getNet().getName()
            );
        }
        if (sitePin == null || !replicaNet.equals(sitePin.getNet())) {
            throw new IllegalStateException(
                "replica output site pin could not be attached to net: "
                    + replicaNet.getName()
            );
        }
    }

    private static Map<String, Object> actualReplicaProof(
        String replicaId,
        Cell replicaCell,
        String outputPin,
        String outputNet,
        String init,
        Map<String, String> logicalPinMapping
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("replica_id", replicaId);
        proof.put("replica_cell", replicaCell.getName());
        proof.put("primitive_type", replicaCell.getType());
        proof.put("site", replicaCell.getSiteName());
        proof.put("bel", replicaCell.getBELName());
        proof.put("output_pin", replicaCell.getName() + "/" + outputPin);
        proof.put("output_net", outputNet);
        proof.put("init", init);
        proof.put("logical_pin_mapping", logicalPinMapping);
        return proof;
    }

    private static List<Map<String, Object>> plannedReplicas(
        List<PlacementTarget> placementTargets,
        int selectedReplicaCount
    ) {
        List<Map<String, Object>> planned = new ArrayList<>();
        for (int index = 0; index < selectedReplicaCount && index < placementTargets.size(); index++) {
            planned.add(placementTargets.get(index).toMap("replica_" + index));
        }
        return planned;
    }

    private static Map<String, Object> actualPlacementMap(String replicaId, Cell replicaCell) {
        Map<String, Object> placement = new LinkedHashMap<>();
        placement.put("replica_id", replicaId);
        placement.put("replica_cell", replicaCell.getName());
        placement.put("site", replicaCell.getSiteName());
        placement.put("bel", replicaCell.getBELName());
        return placement;
    }

    private static List<Map<String, Object>> boundaryInputNetEvidence(
        Design design,
        Cell sourceCell,
        PlacementTarget target
    ) {
        Object evidence = lutBoundaryEvidence(design, sourceCell, target)
            .get("boundary_input_net_evidence");
        List<Map<String, Object>> sanitized = new ArrayList<>();
        if (!(evidence instanceof List<?> entries)) {
            return sanitized;
        }
        for (Object entry : entries) {
            if (entry instanceof Map<?, ?> item) {
                sanitized.add(sanitizedBoundaryInputEvidence(item));
            }
        }
        return sanitized;
    }

    private static Map<String, Object> sanitizedBoundaryInputEvidence(Map<?, ?> item) {
        Map<String, Object> proof = new LinkedHashMap<>();
        for (String key : List.of(
            "source_pin",
            "pin_name",
            "net",
            "physical_driver_cell",
            "physical_driver_site",
            "physical_driver_bel"
        )) {
            Object value = item.get(key);
            proof.put(key, value instanceof String text && !text.isEmpty() ? text : null);
        }
        for (String key : List.of("source_site_pin_count", "sink_site_pin_count", "pip_count")) {
            Object value = item.get(key);
            proof.put(key, value instanceof Number number ? number.intValue() : 0);
        }
        for (String key : List.of(
            "is_static",
            "is_clock",
            "is_control_like",
            "is_fixed",
            "site_local_or_unrouted",
            "safe_vivado_repair"
        )) {
            proof.put(key, Boolean.TRUE.equals(item.get(key)));
        }
        return proof;
    }

    private static List<Map<String, Object>> groupedSinkProofs(
        List<Map<String, Object>> sinkPartition
    ) {
        List<Map<String, Object>> proofs = new ArrayList<>();
        for (Map<String, Object> group : sinkPartition) {
            Object groupId = group.get("group_id");
            Object driver = group.get("driver");
            Object pins = group.get("sink_logical_pins");
            if (!(groupId instanceof String) || !(driver instanceof String) || !(pins instanceof List<?>)) {
                continue;
            }
            Map<String, Object> proof = new LinkedHashMap<>();
            proof.put("group_id", groupId);
            proof.put("status", "proven");
            proof.put("driver", driver);
            proof.put("sink_logical_pins", stringList(pins));
            proofs.add(proof);
        }
        return proofs;
    }

    private static String plannedSinkPartitionMismatch(
        List<SinkGroup> plannedGroups,
        List<Map<String, Object>> actualPartition
    ) {
        Map<String, Set<String>> actualByGroup = new LinkedHashMap<>();
        for (Map<String, Object> item : actualPartition) {
            Object groupId = item.get("group_id");
            Object pins = item.get("sink_logical_pins");
            if (groupId instanceof String id && pins instanceof List<?> pinList) {
                actualByGroup.put(id, new LinkedHashSet<>(stringList(pinList)));
            }
        }
        for (SinkGroup planned : plannedGroups) {
            Set<String> actual = actualByGroup.get(planned.groupId);
            Set<String> expected = new LinkedHashSet<>(planned.sinkPins);
            if (actual == null || !actual.equals(expected)) {
                return "post_apply_sink_partition_mismatch: LUT actual sink group "
                    + planned.groupId
                    + " does not match planned sink ownership";
            }
        }
        return null;
    }

    private static Map<String, Object> changedObjects(
        List<String> replicaCells,
        List<String> changedNets,
        List<Map<String, Object>> replicaPlacements
    ) {
        List<String> sites = new ArrayList<>();
        for (Map<String, Object> placement : replicaPlacements) {
            Object site = placement.get("site");
            if (site instanceof String value && !value.isEmpty()) {
                sites.add(value);
            }
        }
        Map<String, Object> changed = new LinkedHashMap<>();
        changed.put("logical_cells", replicaCells);
        changed.put("logical_nets", changedNets);
        changed.put("physical_cells", replicaCells);
        changed.put("physical_nets", changedNets);
        changed.put("site_instances", uniqueStrings(sites));
        return changed;
    }

    private static Map<String, Object> scalarScoreComponents(Map<String, Object> values) {
        Map<String, Object> scalar = new LinkedHashMap<>();
        if (values != null) {
            for (Map.Entry<String, Object> entry : values.entrySet()) {
                Object value = entry.getValue();
                if (value == null
                    || value instanceof Number
                    || value instanceof String
                    || value instanceof Boolean) {
                    scalar.put(entry.getKey(), value);
                }
            }
        }
        if (scalar.isEmpty()) {
            scalar.put("output_sink_count", 0);
            scalar.put("moved_sink_count", 0);
            scalar.put("planned_replica_count", 0);
        }
        return scalar;
    }

    private static List<String> boundaryNetNames(List<Map<String, Object>> boundaryPins) {
        List<String> names = new ArrayList<>();
        for (Map<String, Object> boundaryPin : boundaryPins) {
            Object netName = boundaryPin.get("net");
            if (netName instanceof String value && !value.isEmpty()) {
                names.add(value);
            }
        }
        return uniqueStrings(names);
    }

    private static List<String> stringList(Object values) {
        List<String> result = new ArrayList<>();
        if (!(values instanceof Collection<?> collection)) {
            return result;
        }
        for (Object value : collection) {
            if (value instanceof String text && !text.isEmpty()) {
                result.add(text);
            }
        }
        return result;
    }
}
