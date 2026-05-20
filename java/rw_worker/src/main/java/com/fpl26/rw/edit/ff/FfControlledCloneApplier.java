package com.fpl26.rw.edit.ff;

import com.fpl26.rw.edit.PostMutationEvidence;
import com.fpl26.rw.edit.ReplicationModels.PinNetEvidence;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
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
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.BoundaryEvidence.boundaryPin;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.PostMutationEvidence.firstEvidenceError;
import static com.fpl26.rw.edit.PostMutationEvidence.pinNetEvidence;
import static com.fpl26.rw.edit.PostMutationEvidence.postMutationEvidence;
import static com.fpl26.rw.edit.SinkRecovery.physicalPinMapping;
import static com.fpl26.rw.edit.SinkRecovery.safeSiteWireNameFromLogicalPin;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.boundaryNetForFfPin;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.controlledFfBoundaryPins;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.controlledFfBoundaryPreconditionError;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.controlledFfSpeculativeLocalDAllowed;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.resetPinForPrimitive;

public final class FfControlledCloneApplier {
    private FfControlledCloneApplier() {
    }

    @FunctionalInterface
    public interface PlacementTargetValidator {
        String validate(PlacementTarget target, List<String> replicaSinkPins);
    }

    @FunctionalInterface
    public interface SinkGroupMover {
        void move(Design design, List<SinkGroup> sinkGroups, String groupId, String netName);
    }

    public static String controlledFfClonePreconditionError(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        String replicationType,
        int selectedReplicaCount,
        List<PlacementTarget> placementTargets,
        List<SinkGroup> sinkGroups,
        boolean onlyUseEmptySites,
        boolean supportedFlipFlop,
        String ecotoolsPrecondition,
        Map<String, Object> plannerScoreComponents,
        PlacementTargetValidator placementTargetValidator
    ) {
        if (!supportedFlipFlop) {
            return "controlled FF clone requires a source FDRE/FDSE/FDCE/FDPE cell";
        }
        if (selectedReplicaCount <= 0) {
            return "controlled FF clone requires at least one replica";
        }
        if (placementTargets.size() < selectedReplicaCount) {
            return "controlled FF clone requires a planned placement target for every replica";
        }
        if (sinkGroups.size() != selectedReplicaCount + 1) {
            return "controlled FF clone requires original plus one sink group per replica";
        }
        if (ecotoolsPrecondition != null) {
            return ecotoolsPrecondition;
        }
        for (int index = 0; index < selectedReplicaCount; index++) {
            PlacementTarget target = placementTargets.get(index);
            String groupId = "replica_" + index;
            List<String> replicaSinkPins = sinkPinsForGroup(sinkGroups, groupId);
            String targetError = placementTargetValidator.validate(target, replicaSinkPins);
            if (targetError != null) {
                return targetError;
            }
            String boundaryError = controlledFfBoundaryPreconditionError(
                design,
                sourceCell,
                sourceNet,
                target
            );
            if (boundaryError != null) {
                if (controlledFfSpeculativeLocalDAllowed(plannerScoreComponents, boundaryError)) {
                    continue;
                }
                return boundaryError;
            }
        }
        return null;
    }

    public static ControlledFfCloneResult applyControlledFfCloneReplication(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        String replicationType,
        String sourceCellName,
        String sourceNetName,
        String driverPin,
        int selectedReplicaCount,
        String clusterPolicy,
        List<PlacementTarget> placementTargets,
        List<SinkGroup> sinkGroups,
        RecoveredSinkSet recoveredOriginalSinks,
        boolean isFfDriverFanoutReplication,
        SinkGroupMover sinkGroupMover
    ) {
        String evidenceError = null;
        List<String> replicaCells = new ArrayList<>();
        List<String> replicaNets = new ArrayList<>();
        for (int index = 0; index < selectedReplicaCount; index++) {
            PlacementTarget target = placementTargets.get(index);
            Cell replicaCell = null;
            Net replicaNet = null;
            try {
                replicaCell = design.createAndPlaceCell(
                    sourceEdifParentCell(sourceCell),
                    uniqueCellName(design, sourceCell.getName() + "_controlled_clone_" + index),
                    Unisim.valueOf(sourceCell.getType()),
                    target.resolveSite(design),
                    target.resolveBel(design)
                );
                copySemanticFfProperties(sourceCell, replicaCell);
                replicaCells.add(replicaCell.getName());
            } catch (RuntimeException exc) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "controlled FF replica creation failed: " + exc.getMessage()
                );
            }
            if (replicaCell == null) {
                continue;
            }
            for (String pinName : controlledFfBoundaryPins(sourceCell)) {
                Net boundaryNet = boundaryNetForFfPin(design, sourceCell, pinName);
                if (boundaryNet == null) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "controlled FF boundary net is unavailable: "
                            + sourceCell.getName()
                            + "/"
                            + pinName
                    );
                    continue;
                }
                try {
                    connectControlledFfBoundaryPin(
                        design,
                        sourceCell,
                        replicaCell,
                        pinName,
                        boundaryNet
                    );
                } catch (RuntimeException exc) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "controlled FF boundary connect failed for "
                            + replicaCell.getName()
                            + "/"
                            + pinName
                            + ": "
                            + exc.getMessage()
                    );
                    continue;
                }
                PinNetEvidence sourcePinNet = pinNetEvidence(
                    design,
                    sourceCell.getName(),
                    pinName
                );
                PinNetEvidence replicaPinNet = pinNetEvidence(
                    design,
                    replicaCell.getName(),
                    pinName
                );
                if (!sourcePinNet.sameNet(replicaPinNet)) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "controlled FF boundary pin did not preserve source net: "
                            + replicaCell.getName()
                            + "/"
                            + pinName
                    );
                }
            }
            try {
                replicaNet = design.createNet(replicaQNetName(design, sourceCell));
                connectControlledFfOutputPin(replicaCell, replicaNet);
                replicaNets.add(replicaNet.getName());
            } catch (RuntimeException exc) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "controlled FF Q net creation/connect failed: " + exc.getMessage()
                );
            }
            if (replicaNet != null) {
                try {
                    sinkGroupMover.move(
                        design,
                        sinkGroups,
                        "replica_" + index,
                        replicaNet.getName()
                    );
                } catch (RuntimeException exc) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "controlled FF selected-sink reassignment failed: " + exc.getMessage()
                    );
                }
            }
            String pinProofError = controlledFfPinMappingProofError(replicaCell, sourceCell);
            if (pinProofError != null) {
                evidenceError = firstEvidenceError(evidenceError, pinProofError);
            }
            if (replicaNet != null) {
                String replicaQNet = connectedNetNameStrict(design, replicaCell.getName(), "Q");
                if (!replicaNet.getName().equals(replicaQNet)) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "controlled FF replica Q site-wire evidence does not match replica Q net"
                    );
                }
            }
            if (!target.site.equals(replicaCell.getSiteName())
                || !target.bel.equals(replicaCell.getBELName())) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "controlled FF replica placement does not match planned site/BEL"
                );
            }
        }
        PostMutationEvidence evidence = postMutationEvidence(
            design,
            replicationType,
            sourceCellName,
            sourceNetName,
            driverPin,
            selectedReplicaCount,
            clusterPolicy,
            recoveredOriginalSinks,
            replicaCells,
            replicaNets,
            sourceCell.getType(),
            ffSemanticProperties(sourceCell),
            controlledFfBoundaryPins(sourceCell),
            isFfDriverFanoutReplication,
            evidenceError
        );
        List<String> changedNets = new ArrayList<>();
        changedNets.add(sourceNet.getName());
        changedNets.addAll(replicaNets);
        changedNets.addAll(boundaryNetNames(evidence.preservedBoundaryPins));
        return new ControlledFfCloneResult(
            replicaCells,
            replicaNets,
            uniqueStrings(changedNets),
            evidence.originalSinks,
            evidence.sinkPartition,
            evidence.sinkRepartition,
            evidence.preservedBoundaryPins,
            Map.of("ff_driver_fanout", ffDriverFanoutProofData(
                sourceCellName,
                sourceCell.getType(),
                replicaCells,
                evidence.sinkRepartition,
                ffCellPropertyPreservationProof(design, sourceCell, replicaCells)
            )),
            sourceCell.getType(),
            ffInitValue(sourceCell),
            evidence.evidenceError
        );
    }

    public static String ffPreconditionReason(String message) {
        if (message.startsWith("FF-driver fanout below replication threshold")) {
            return "ff_driver_fanout_below_threshold";
        }
        if (message.startsWith("FF-driver sink lacks placement-region evidence")) {
            return "missing_sink_region_evidence";
        }
        if (message.startsWith("FF-driver data boundary net evidence is unavailable")) {
            return "unresolved_ff_data_boundary";
        }
        if (message.startsWith("FF-driver data boundary net is unresolved")) {
            return "unresolved_ff_data_boundary";
        }
        if (message.startsWith("FF-driver data boundary net is unsafe")) {
            return "unsafe_ff_data_boundary";
        }
        return "ff_driver_precondition_failed";
    }

    public static String controlledFfPinMappingProofError(Cell replicaCell, Cell sourceCell) {
        for (String pinName : controlledFfBoundaryPins(sourceCell)) {
            String physical = physicalPinMapping(replicaCell, pinName);
            String wire = safeSiteWireNameFromLogicalPin(replicaCell, pinName);
            if (physical == null || physical.isEmpty() || wire == null || wire.isEmpty()) {
                return "controlled FF replica logical-to-physical pin mapping is unavailable for "
                    + replicaCell.getName()
                    + "/"
                    + pinName;
            }
        }
        String qPhysical = physicalPinMapping(replicaCell, "Q");
        String qWire = safeSiteWireNameFromLogicalPin(replicaCell, "Q");
        if (qPhysical == null || qPhysical.isEmpty() || qWire == null || qWire.isEmpty()) {
            return "controlled FF replica logical-to-physical pin mapping is unavailable for "
                + replicaCell.getName()
                + "/Q";
        }
        return null;
    }

    public static String ffInitValue(Cell cell) {
        String init = cell == null ? null : cell.getPropertyValueString("INIT");
        if (init != null && !init.isEmpty()) {
            return init;
        }
        String primitiveType = cell == null ? null : cell.getType();
        if ("FDSE".equals(primitiveType) || "FDPE".equals(primitiveType)) {
            return "1'b1";
        }
        return "1'b0";
    }

    public static final List<String> SEMANTIC_FF_PROPERTY_NAMES = List.of(
        "INIT",
        "IS_C_INVERTED",
        "IS_D_INVERTED",
        "IS_CE_INVERTED",
        "IS_R_INVERTED",
        "IS_S_INVERTED",
        "IS_CLR_INVERTED",
        "IS_PRE_INVERTED",
        "SRVAL"
    );

    public static Map<String, String> ffSemanticProperties(Cell cell) {
        Map<String, String> properties = new LinkedHashMap<>();
        for (String propertyName : SEMANTIC_FF_PROPERTY_NAMES) {
            String value = ffSemanticPropertyValue(cell, propertyName);
            if (value != null && !value.isEmpty()) {
                properties.put(propertyName, value);
            }
        }
        properties.putIfAbsent("INIT", ffInitValue(cell));
        return properties;
    }

    public static String ffSemanticPropertyValue(Cell cell, String propertyName) {
        if ("INIT".equals(propertyName)) {
            return ffInitValue(cell);
        }
        return cell == null ? null : cell.getPropertyValueString(propertyName);
    }

    public static List<Map<String, Object>> ffCellPropertyPreservationProof(
        Design design,
        Cell sourceCell,
        List<String> replicaCells
    ) {
        List<Map<String, Object>> rows = new ArrayList<>();
        Map<String, String> sourceProperties = ffSemanticProperties(sourceCell);
        for (String replicaCellName : replicaCells) {
            Cell replicaCell = design == null ? null : design.getCell(replicaCellName);
            Map<String, String> replicaProperties = new LinkedHashMap<>();
            for (String propertyName : sourceProperties.keySet()) {
                String replicaValue = ffSemanticPropertyValue(replicaCell, propertyName);
                if (replicaValue != null && !replicaValue.isEmpty()) {
                    replicaProperties.put(propertyName, replicaValue);
                }
            }
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("source_cell", sourceCell == null ? "" : sourceCell.getName());
            row.put("replica_cell", replicaCellName);
            row.put("primitive_type", sourceCell == null ? "" : sourceCell.getType());
            row.put("properties", new LinkedHashMap<>(sourceProperties));
            row.put("replica_properties", replicaProperties);
            row.put(
                "preservation_status",
                sourceProperties.equals(replicaProperties) ? "proven" : "failed"
            );
            rows.add(row);
        }
        return rows;
    }

    private static void copySemanticFfProperties(Cell sourceCell, Cell replicaCell) {
        for (Map.Entry<String, String> entry : ffSemanticProperties(sourceCell).entrySet()) {
            replicaCell.addProperty(entry.getKey(), entry.getValue());
        }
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

    private static String replicaQNetName(Design design, Cell sourceCell) {
        String localName = "controlled_q";
        if (sourceCell != null && sourceCell.getEDIFCellInst() != null) {
            localName = sourceCell.getEDIFCellInst().getName() + "_controlled_q";
        }
        String parentPrefix = "";
        if (
            sourceCell != null
                && sourceCell.getEDIFHierCellInst() != null
                && sourceCell.getEDIFHierCellInst().getParent() != null
        ) {
            parentPrefix = sourceCell
                .getEDIFHierCellInst()
                .getParent()
                .getFullHierarchicalInstName();
        }
        String baseName = parentPrefix == null || parentPrefix.isEmpty()
            ? localName
            : parentPrefix + "/" + localName;
        return uniqueNetName(design, baseName);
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

    private static void connectControlledFfBoundaryPin(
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
                "source logical net is unavailable for " + sourceCell.getName() + "/" + logicalPinName
            );
        }
        EDIFCellInst replicaInst = replicaCell.getEDIFCellInst();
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
            } else if (
                replicaLogicalNet != logicalNet && !replicaLogicalNet.equals(logicalNet)
            ) {
                throw new IllegalStateException(
                    "replica pin is already connected to a different logical net: "
                        + replicaCell.getName()
                        + "/"
                        + logicalPinName
                );
            }
        }
        String physicalNetName = connectedNetNameStrict(
            design,
            replicaCell.getName(),
            logicalPinName
        );
        if (boundaryNet.getName().equals(physicalNetName)) {
            return;
        }
        boundaryNet.connect(replicaCell, logicalPinName);
    }

    private static void connectControlledFfOutputPin(Cell replicaCell, Net replicaNet) {
        EDIFNet logicalNet = replicaNet.getLogicalNet();
        if (logicalNet == null && replicaNet.getLogicalHierNet() != null) {
            logicalNet = replicaNet.getLogicalHierNet().getNet();
        }
        if (logicalNet == null) {
            throw new IllegalStateException(
                "replica Q net has no logical net: " + replicaNet.getName()
            );
        }
        EDIFCellInst replicaInst = replicaCell.getEDIFCellInst();
        EDIFPortInst qPort = replicaInst.getPortInst("Q");
        if (qPort == null) {
            logicalNet.createPortInst("Q", replicaInst);
        } else {
            EDIFNet qLogicalNet = qPort.getNet();
            if (qLogicalNet == null) {
                qLogicalNet = qPort.getInternalNet();
            }
            if (qLogicalNet == null) {
                logicalNet.addPortInst(qPort);
            } else if (qLogicalNet != logicalNet && !qLogicalNet.equals(logicalNet)) {
                throw new IllegalStateException(
                    "replica Q pin is already connected to a different logical net"
                );
            }
        }
        String sitePinName = replicaCell.getCorrespondingSitePinName("Q");
        if (sitePinName == null || sitePinName.isEmpty()) {
            throw new IllegalStateException(
                "replica Q has no corresponding site pin: " + replicaCell.getName()
            );
        }
        SiteInst siteInst = replicaCell.getSiteInst();
        if (siteInst == null) {
            throw new IllegalStateException(
                "replica Q cell has no SiteInst: " + replicaCell.getName()
            );
        }
        SitePinInst sitePin = siteInst.getSitePinInst(sitePinName);
        if (sitePin == null) {
            sitePin = replicaNet.createPin(sitePinName, siteInst);
        } else if (sitePin.getNet() == null) {
            replicaNet.addPin(sitePin);
        } else if (!sitePin.getNet().equals(replicaNet)) {
            throw new IllegalStateException(
                "replica Q site pin is already connected to net: " + sitePin.getNet().getName()
            );
        }
        if (sitePin == null || !replicaNet.equals(sitePin.getNet())) {
            throw new IllegalStateException(
                "replica Q site pin could not be attached to net: " + replicaNet.getName()
            );
        }
    }

    private static List<String> sinkPinsForGroup(List<SinkGroup> sinkGroups, String groupId) {
        for (SinkGroup group : sinkGroups) {
            if (group.groupId.equals(groupId)) {
                return group.sinkPins;
            }
        }
        return List.of();
    }

    private static Map<String, Object> ffDriverFanoutProofData(
        String sourceCellName,
        String primitiveType,
        List<String> replicaCells,
        Map<String, List<String>> sinkRepartition,
        List<Map<String, Object>> cellPropertyPreservation
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("original_ff", sourceCellName);
        proof.put("clock_pin", sourceCellName + "/C");
        String resetPin = resetPinForPrimitive(primitiveType);
        List<String> controls = new ArrayList<>();
        controls.add(sourceCellName + "/CE");
        if (resetPin != null) {
            controls.add(sourceCellName + "/" + resetPin);
        }
        proof.put("control_pins", controls);
        proof.put("data_pin", sourceCellName + "/D");
        proof.put("sink_repartition", sinkRepartition);
        proof.put("replica_ffs", replicaCells);
        proof.put("cell_property_preservation", cellPropertyPreservation);
        return proof;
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

    private static List<String> uniqueStrings(List<String> values) {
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

    public static final class ControlledFfCloneResult {
        public final List<String> replicaCells;
        public final List<String> replicaNets;
        public final List<String> changedNets;
        public final List<Map<String, Object>> originalSinks;
        public final List<Map<String, Object>> sinkPartition;
        public final Map<String, List<String>> sinkRepartition;
        public final List<Map<String, Object>> preservedBoundaryPins;
        public final Map<String, Object> variantProof;
        public final String sourcePrimitiveType;
        public final String sourceInitValue;
        public final String evidenceError;

        private ControlledFfCloneResult(
            List<String> replicaCells,
            List<String> replicaNets,
            List<String> changedNets,
            List<Map<String, Object>> originalSinks,
            List<Map<String, Object>> sinkPartition,
            Map<String, List<String>> sinkRepartition,
            List<Map<String, Object>> preservedBoundaryPins,
            Map<String, Object> variantProof,
            String sourcePrimitiveType,
            String sourceInitValue,
            String evidenceError
        ) {
            this.replicaCells = replicaCells;
            this.replicaNets = replicaNets;
            this.changedNets = changedNets;
            this.originalSinks = originalSinks;
            this.sinkPartition = sinkPartition;
            this.sinkRepartition = sinkRepartition;
            this.preservedBoundaryPins = preservedBoundaryPins;
            this.variantProof = variantProof;
            this.sourcePrimitiveType = sourcePrimitiveType;
            this.sourceInitValue = sourceInitValue;
            this.evidenceError = evidenceError;
        }
    }
}
