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
import com.xilinx.rapidwright.design.SitePinInst;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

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
        String repairMode,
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
        List<String> alternativeSinkPinsBefore = sitePinNames(equivalent.alternativeNet.getSinkPins());
        Map<String, List<String>> plannedReassignment = plannedEquivalentSinkReassignment(
            sinkGroups,
            driverPin,
            equivalent.driverPin
        );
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
        List<String> alternativeSinkPinsAfter = sitePinNames(equivalent.alternativeNet.getSinkPins());
        Map<String, Object> changedObjects = changedObjectScope(
            sourceNet.getName(),
            equivalent.alternativeNet.getName()
        );
        Map<String, Object> repairScope = repairScope(
            repairMode,
            sourceNet.getName(),
            equivalent.alternativeNet.getName()
        );
        String evidenceError = firstEvidenceError(
            evidence.evidenceError,
            alternativeSinkPinsAfter.containsAll(alternativeSinkPinsBefore)
                ? null
                : "equivalent-driver alternative net lost existing sinks after rewire"
        );
        Map<String, Object> proof = Map.of(
            "equivalent_driver_rewire",
            equivalentDriverRewireProof(
                sourceCell,
                sourceNet,
                driverPin,
                equivalent,
                structuralProof,
                boundaryPins,
                plannedReassignment,
                evidence.sinkRepartition,
                alternativeSinkPinsBefore,
                alternativeSinkPinsAfter,
                changedObjects,
                repairScope,
                plannerScoreComponents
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
            evidenceError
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
        Cell sourceCell,
        Net sourceNet,
        String sourceDriverPin,
        EquivalentDriverCandidate equivalent,
        Map<String, Object> structuralProof,
        List<Map<String, Object>> boundaryPins,
        Map<String, List<String>> plannedSinkReassignment,
        Map<String, List<String>> actualSinkReassignment,
        List<String> alternativeSinkPinsBefore,
        List<String> alternativeSinkPinsAfter,
        Map<String, Object> changedObjects,
        Map<String, Object> repairScope,
        Map<String, Object> plannerScoreComponents
    ) {
        List<Map<String, Object>> boundaryEquivalence = new ArrayList<>();
        for (Map<String, Object> item : boundaryPins) {
            Map<String, Object> entry = new LinkedHashMap<>();
            entry.put("source_pin", item.get("source_pin"));
            entry.put("alternative_pin", item.get("equivalent_pin"));
            entry.put("equivalence", "same_net");
            boundaryEquivalence.add(entry);
        }
        Map<String, String> inputNetByPin = Map.of();
        Object structuralInputMap = structuralProof.get("input_net_by_pin");
        if (structuralInputMap instanceof Map<?, ?> structuralMap) {
            inputNetByPin = new LinkedHashMap<>();
            for (Map.Entry<?, ?> entry : structuralMap.entrySet()) {
                inputNetByPin.put(String.valueOf(entry.getKey()), String.valueOf(entry.getValue()));
            }
        }
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("original_driver", driverProof(
            sourceCell,
            sourceNet,
            sourceDriverPin,
            inputNetByPin
        ));
        proof.put("alternative_driver", driverProof(
            equivalent.alternativeCell,
            equivalent.alternativeNet,
            equivalent.driverPin,
            inputNetByPin
        ));
        proof.put("structural_equivalence_proof", structuralProof);
        proof.put("boundary_input_equivalence", boundaryEquivalence);
        proof.put("planned_sink_reassignment", plannedSinkReassignment);
        proof.put("actual_sink_reassignment", actualSinkReassignment);
        proof.put("selected_sink_reassignment", actualSinkReassignment);
        proof.put("alternative_net_before_after", alternativeNetBeforeAfter(
            equivalent.alternativeNet.getName(),
            alternativeSinkPinsBefore,
            alternativeSinkPinsAfter
        ));
        proof.put("changed_objects", changedObjects);
        proof.put("vivado_repair_scope", repairScope);
        proof.put("topology_score_components", scalarTopologyScoreComponents(plannerScoreComponents));
        proof.put("no_state_divergence_proof", noStateDivergenceProof(structuralProof));
        return proof;
    }

    private static Map<String, Object> driverProof(
        Cell cell,
        Net net,
        String driverPin,
        Map<String, String> inputNetByPin
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("cell", cell == null ? "" : cell.getName());
        proof.put("driver_pin", driverPin == null ? "" : driverPin);
        proof.put("net", net == null ? "" : net.getName());
        proof.put("primitive_type", cell == null ? "" : cell.getType());
        proof.put("site", cell == null ? "" : stringOrEmpty(cell.getSiteName()));
        proof.put("bel", cell == null ? "" : stringOrEmpty(cell.getBELName()));
        proof.put("init", lutInit(cell));
        proof.put("input_net_by_pin", inputNetByPin == null ? Map.of() : inputNetByPin);
        return proof;
    }

    private static Map<String, List<String>> plannedEquivalentSinkReassignment(
        List<SinkGroup> sinkGroups,
        String sourceDriverPin,
        String alternativeDriverPin
    ) {
        Map<String, List<String>> reassignment = new LinkedHashMap<>();
        reassignment.put(sourceDriverPin, new ArrayList<>());
        reassignment.put(alternativeDriverPin, new ArrayList<>());
        for (SinkGroup group : sinkGroups) {
            String driver = "original".equals(group.groupId) ? sourceDriverPin : alternativeDriverPin;
            List<String> pins = reassignment.computeIfAbsent(driver, ignored -> new ArrayList<>());
            for (String pin : group.sinkPins) {
                if (pin != null && !pin.isEmpty() && !pins.contains(pin)) {
                    pins.add(pin);
                }
            }
        }
        return reassignment;
    }

    private static Map<String, Object> alternativeNetBeforeAfter(
        String netName,
        List<String> before,
        List<String> after
    ) {
        List<String> beforePins = uniqueStrings(before);
        List<String> afterPins = uniqueStrings(after);
        List<String> preserved = new ArrayList<>();
        for (String pin : beforePins) {
            if (afterPins.contains(pin)) {
                preserved.add(pin);
            }
        }
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("net", netName);
        evidence.put("before_fanout", beforePins.size());
        evidence.put("after_fanout", afterPins.size());
        evidence.put("existing_sink_site_pins_before", beforePins);
        evidence.put("sink_site_pins_after", afterPins);
        evidence.put("preserved_existing_sink_site_pins", preserved);
        evidence.put("preserved_existing_sinks", preserved.size() == beforePins.size());
        return evidence;
    }

    private static Map<String, Object> changedObjectScope(String sourceNetName, String alternativeNetName) {
        List<String> changedNets = uniqueStrings(List.of(sourceNetName, alternativeNetName));
        Map<String, Object> changed = new LinkedHashMap<>();
        changed.put("logical_cells", List.of());
        changed.put("logical_nets", changedNets);
        changed.put("physical_cells", List.of());
        changed.put("physical_nets", changedNets);
        changed.put("site_instances", List.of());
        return changed;
    }

    private static Map<String, Object> repairScope(
        String repairMode,
        String sourceNetName,
        String alternativeNetName
    ) {
        Map<String, Object> scope = new LinkedHashMap<>();
        scope.put("mode", repairMode == null || repairMode.isEmpty() ? "targeted_nets_delay" : repairMode);
        scope.put("net_names", uniqueStrings(List.of(sourceNetName, alternativeNetName)));
        scope.put("cell_names", List.of());
        scope.put("pin_names", List.of());
        return scope;
    }

    private static Map<String, Object> noStateDivergenceProof(Map<String, Object> structuralProof) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("method", "combinational_lut_same_inputs_and_init_v1");
        proof.put("structural_proof_digest", structuralProof.get("digest"));
        proof.put("stateful_elements_proven_absent", true);
        proof.put("reason", "same LUT primitive, INIT, and connected input nets");
        return proof;
    }

    private static Map<String, Object> scalarTopologyScoreComponents(
        Map<String, Object> plannerScoreComponents
    ) {
        Map<String, Object> components = new LinkedHashMap<>();
        components.put("equivalent_driver_proof_shape", "planned_actual_reassignment_v1");
        if (plannerScoreComponents == null) {
            return components;
        }
        for (Map.Entry<String, Object> entry : plannerScoreComponents.entrySet()) {
            Object value = entry.getValue();
            if (
                value == null
                    || value instanceof Number
                    || value instanceof String
                    || value instanceof Boolean
            ) {
                components.put(entry.getKey(), value);
            }
        }
        return components;
    }

    private static List<String> sitePinNames(Collection<SitePinInst> pins) {
        if (pins == null) {
            return List.of();
        }
        Set<String> names = new LinkedHashSet<>();
        for (SitePinInst pin : pins) {
            String name = pin == null ? "" : pin.getName();
            if (!name.isEmpty()) {
                names.add(name);
            }
        }
        return new ArrayList<>(names);
    }

    private static String firstEvidenceError(String current, String next) {
        return current == null ? next : current;
    }

    private static String stringOrEmpty(String value) {
        return value == null ? "" : value;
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
