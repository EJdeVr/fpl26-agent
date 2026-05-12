package com.fpl26.rw.edit.equivalent;

import com.fpl26.rw.edit.PostMutationEvidence;
import com.fpl26.rw.edit.ReplicationModels.LogicalPin;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.fpl26.rw.edit.ReplicationModels.TacticMutationResult;
import com.fpl26.rw.edit.lut.LutCellReplication;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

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
import static com.fpl26.rw.edit.PostMutationEvidence.postMutationEvidenceForDrivers;
import static com.fpl26.rw.edit.ReplicationCertificateBuilder.prefixedSha256;
import static com.fpl26.rw.edit.lut.LutCellReplication.connectedLutInputPins;
import static com.fpl26.rw.edit.lut.LutCellReplication.lutInit;
import static com.fpl26.rw.edit.lut.LutCellReplication.sourcePhysicalDriverPin;
import static com.fpl26.rw.edit.lut.LutCellReplication.uniqueStrings;

public final class EquivalentDriverRewire {
    private EquivalentDriverRewire() {
    }

    @FunctionalInterface
    public interface SinkGroupMover {
        void move(Design design, List<SinkGroup> sinkGroups, String groupId, String targetNetName);
    }

    public static TacticMutationResult applyEquivalentDriverRewire(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        String replicationType,
        String sourceCellName,
        String driverPin,
        String alternativeDriverCellName,
        String alternativeNetName,
        String alternativeDriverPin,
        List<SinkGroup> sinkGroups,
        String clusterPolicy,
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
        EquivalentDriverCandidate equivalent = resolveEquivalentDriverCandidate(
            design,
            sourceCell,
            sourceNet,
            alternativeDriverCellName,
            alternativeNetName,
            alternativeDriverPin
        );
        if (equivalent == null) {
            return TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNet.getName(),
                sourceIsBroadControl,
                "equivalent-driver structural proof failed before reconnect"
            );
        }
        Map<String, Object> structuralProof = equivalentStructuralProof(
            design,
            sourceCell,
            equivalent.alternativeCell
        );
        if (structuralProof.isEmpty()) {
            return TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNet.getName(),
                sourceIsBroadControl,
                "equivalent-driver proof became heuristic rather than structural"
            );
        }
        sinkGroupMover.move(design, sinkGroups, "alternative", equivalent.alternativeNet.getName());
        sinkGroupMover.move(design, sinkGroups, "replica_0", equivalent.alternativeNet.getName());
        Map<String, String> driverByGroup = new LinkedHashMap<>();
        driverByGroup.put("original", driverPin);
        driverByGroup.put("alternative", equivalent.driverPin);
        driverByGroup.put("replica_0", equivalent.driverPin);
        List<Map<String, Object>> boundaryPins = equivalentBoundaryPins(
            design,
            sourceCell,
            equivalent.alternativeCell
        );
        PostMutationEvidence evidence = postMutationEvidenceForDrivers(
            design,
            recoveredOriginalSinks,
            driverByGroup,
            clusterPolicy,
            boundaryPins.isEmpty()
                ? "equivalent-driver boundary input equivalence is unavailable"
                : null
        );
        Map<String, Object> proof = Map.of(
            "equivalent_driver_rewire",
            equivalentDriverRewireProof(
                sourceCellName,
                equivalent,
                structuralProof,
                boundaryPins,
                evidence.sinkRepartition
            )
        );
        return new TacticMutationResult(
            design,
            replicationType,
            "equivalent_driver_rewire_v1",
            sourceNet.getName(),
            sourceCell.getType(),
            sourcePhysicalDriverPin(sourceNet),
            sourceIsBroadControl,
            List.of(),
            List.of(),
            List.of(),
            uniqueStrings(List.of(sourceNet.getName(), equivalent.alternativeNet.getName())),
            evidence.originalSinks,
            evidence.sinkPartition,
            evidence.sinkRepartition,
            boundaryPins,
            proof,
            "equivalent_driver",
            evidence.evidenceError
        );
    }

    public static EquivalentDriverCandidate findEquivalentDriver(
        Design design,
        Cell sourceCell,
        Net sourceNet
    ) {
        for (Cell candidate : design.getCells()) {
            if (candidate == null || candidate.getName().equals(sourceCell.getName())) {
                continue;
            }
            if (!LutCellReplication.isSupportedLutCell(candidate)) {
                continue;
            }
            Map<String, Object> proof = equivalentStructuralProof(design, sourceCell, candidate);
            if (proof.isEmpty()) {
                continue;
            }
            String outputPin = "O";
            String netName = connectedNetNameStrict(design, candidate.getName(), outputPin);
            Net alternativeNet = netName == null ? null : design.getNet(netName);
            if (equivalentAlternativeNetSafetyError(sourceNet, alternativeNet) != null) {
                continue;
            }
            return new EquivalentDriverCandidate(
                candidate,
                alternativeNet,
                candidate.getName() + "/" + outputPin
            );
        }
        return null;
    }

    public static EquivalentDriverCandidate resolveEquivalentDriverCandidate(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        String alternativeDriverCellName,
        String alternativeNetName,
        String alternativeDriverPin
    ) {
        if (
            alternativeDriverCellName == null
                || alternativeDriverCellName.isEmpty()
                || alternativeNetName == null
                || alternativeNetName.isEmpty()
                || alternativeDriverPin == null
                || alternativeDriverPin.isEmpty()
        ) {
            return null;
        }
        Cell alternativeCell = design.getCell(alternativeDriverCellName);
        Net alternativeNet = design.getNet(alternativeNetName);
        if (alternativeCell == null
            || alternativeNet == null
            || !LutCellReplication.isSupportedLutCell(alternativeCell)) {
            return null;
        }
        if (equivalentAlternativeNetSafetyError(sourceNet, alternativeNet) != null) {
            return null;
        }
        LogicalPin alternativePin = LogicalPin.from(alternativeDriverPin);
        if (
            alternativePin == null
                || !alternativePin.cellName.equals(alternativeCell.getName())
                || !alternativePin.pinName.equals("O")
        ) {
            return null;
        }
        String drivenNet = connectedNetNameStrict(
            design,
            alternativePin.cellName,
            alternativePin.pinName
        );
        if (!alternativeNet.getName().equals(drivenNet)) {
            return null;
        }
        if (equivalentStructuralProof(design, sourceCell, alternativeCell).isEmpty()) {
            return null;
        }
        return new EquivalentDriverCandidate(alternativeCell, alternativeNet, alternativeDriverPin);
    }

    public static String equivalentAlternativeNetSafetyError(Net sourceNet, Net alternativeNet) {
        if (alternativeNet == null) {
            return "equivalent-driver alternative net is unavailable";
        }
        return equivalentAlternativeNetSafetyErrorFromFacts(
            sourceNet == null ? "" : sourceNet.getName(),
            alternativeNet.getName(),
            sourceNet != null && alternativeNet.equals(sourceNet),
            alternativeNet.isStaticNet(),
            alternativeNet.isClockNet(),
            routeFixed(alternativeNet)
        );
    }

    public static String equivalentAlternativeNetSafetyErrorFromFacts(
        String sourceNetName,
        String alternativeNetName,
        boolean sameAsSource,
        boolean staticNet,
        boolean clockNet,
        boolean fixedRoute
    ) {
        String safeAlternativeName = alternativeNetName == null ? "" : alternativeNetName;
        String safeSourceName = sourceNetName == null ? "" : sourceNetName;
        if (
            sameAsSource
                || (!safeSourceName.isEmpty() && safeSourceName.equals(safeAlternativeName))
        ) {
            return "equivalent-driver alternative net must differ from source net";
        }
        if (
            staticNet
                || staticLike(safeAlternativeName)
                || clockNet
                || clockLike(safeAlternativeName)
                || controlLike(safeAlternativeName)
        ) {
            return "equivalent-driver alternative net is clock/static/control-like: "
                + safeAlternativeName;
        }
        if (fixedRoute) {
            return "equivalent-driver alternative net has fixed routing: "
                + safeAlternativeName;
        }
        return null;
    }

    public static Map<String, Object> equivalentStructuralProof(
        Design design,
        Cell sourceCell,
        Cell alternativeCell
    ) {
        if (!LutCellReplication.isSupportedLutCell(sourceCell)
            || !LutCellReplication.isSupportedLutCell(alternativeCell)) {
            return Map.of();
        }
        if (!sourceCell.getType().equals(alternativeCell.getType())) {
            return Map.of();
        }
        String sourceInit = lutInit(sourceCell);
        String alternativeInit = lutInit(alternativeCell);
        if (sourceInit == null || !sourceInit.equals(alternativeInit)) {
            return Map.of();
        }
        Map<String, String> inputNetByPin = connectedLutInputNetByPin(design, sourceCell);
        Map<String, String> alternativeInputNetByPin = connectedLutInputNetByPin(
            design,
            alternativeCell
        );
        if (inputNetByPin.isEmpty()) {
            return Map.of();
        }
        if (!inputNetByPin.equals(alternativeInputNetByPin)) {
            return Map.of();
        }
        Map<String, Object> semantic = new LinkedHashMap<>();
        semantic.put("method", "same_lut_init_and_inputs_v1");
        semantic.put("primitive_type", sourceCell.getType());
        semantic.put("init", sourceInit);
        semantic.put("input_net_by_pin", inputNetByPin);
        Map<String, Object> proof = new LinkedHashMap<>(semantic);
        proof.put("digest", prefixedSha256("structural-sha256", semantic));
        return proof;
    }

    public static Map<String, String> connectedLutInputNetByPin(Design design, Cell cell) {
        Map<String, String> inputNetByPin = new LinkedHashMap<>();
        for (String sourcePin : connectedLutInputPins(design, cell)) {
            LogicalPin pin = LogicalPin.from(sourcePin);
            if (pin == null) {
                return Map.of();
            }
            String netName = connectedNetNameStrict(design, cell.getName(), pin.pinName);
            if (netName != null) {
                inputNetByPin.put(pin.pinName, netName);
            }
        }
        return inputNetByPin;
    }

    public static List<Map<String, Object>> equivalentBoundaryPins(
        Design design,
        Cell sourceCell,
        Cell alternativeCell
    ) {
        List<Map<String, Object>> pins = new ArrayList<>();
        for (String sourcePin : connectedLutInputPins(design, sourceCell)) {
            LogicalPin pin = LogicalPin.from(sourcePin);
            if (pin == null) {
                continue;
            }
            String netName = connectedNetNameStrict(design, sourceCell.getName(), pin.pinName);
            String alternativeNetName = connectedNetNameStrict(
                design,
                alternativeCell.getName(),
                pin.pinName
            );
            if (netName != null && netName.equals(alternativeNetName)) {
                pins.add(boundaryPin(
                    sourceCell.getName() + "/" + pin.pinName,
                    null,
                    alternativeCell.getName() + "/" + pin.pinName,
                    netName
                ));
            }
        }
        return pins;
    }

    public static Map<String, Object> equivalentDriverRewireProof(
        String sourceCellName,
        EquivalentDriverCandidate equivalent,
        Map<String, Object> structuralProof,
        List<Map<String, Object>> boundaryPins,
        Map<String, List<String>> sinkRepartition
    ) {
        List<Map<String, Object>> boundaryEquivalence = new ArrayList<>();
        for (Map<String, Object> item : boundaryPins) {
            Map<String, Object> entry = new LinkedHashMap<>();
            entry.put("source_pin", item.get("source_pin"));
            entry.put("alternative_pin", item.get("equivalent_pin"));
            entry.put("equivalence", "same_net");
            boundaryEquivalence.add(entry);
        }
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("original_driver", sourceCellName);
        proof.put("alternative_driver", equivalent.alternativeCell.getName());
        proof.put("structural_equivalence_proof", structuralProof);
        proof.put("boundary_input_equivalence", boundaryEquivalence);
        proof.put("selected_sink_reassignment", sinkRepartition);
        proof.put("no_state_divergence_proof", "combinational_lut_same_inputs_and_init_v1");
        return proof;
    }

    public static final class EquivalentDriverCandidate {
        public final Cell alternativeCell;
        public final Net alternativeNet;
        public final String driverPin;

        public EquivalentDriverCandidate(Cell alternativeCell, Net alternativeNet, String driverPin) {
            this.alternativeCell = alternativeCell;
            this.alternativeNet = alternativeNet;
            this.driverPin = driverPin;
        }
    }
}
