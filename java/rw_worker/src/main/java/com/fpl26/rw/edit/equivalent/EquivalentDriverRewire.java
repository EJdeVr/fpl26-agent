package com.fpl26.rw.edit.equivalent;

import com.fpl26.rw.edit.LogicalNetIndex;
import com.fpl26.rw.edit.PostMutationEvidence;
import com.fpl26.rw.edit.PlacementSearch.SiteCentroid;
import com.fpl26.rw.edit.PlacementSearch.SitePoint;
import com.fpl26.rw.edit.ReplicationModels.LogicalPin;
import com.fpl26.rw.edit.ReplicationModels.PlannerAdmissionTier;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.fpl26.rw.edit.ReplicationModels.SinkSiteEvidence;
import com.fpl26.rw.edit.ReplicationModels.TacticMutationResult;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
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
import static com.fpl26.rw.edit.PlacementSearch.centroidPoint;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.PostMutationEvidence.postMutationEvidenceForDrivers;
import static com.fpl26.rw.edit.ReplicationCertificateBuilder.prefixedSha256;
import static com.fpl26.rw.edit.ReplicationModels.putPlannerAdmissionEvidence;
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
        EquivalentDriverMutationResult mutation = applyEquivalentDriverRewireToDesign(
            design,
            new EquivalentDriverPlanData(
                replicationType,
                sourceCell == null ? sourceCellName : sourceCell.getName(),
                sourceNet == null ? "" : sourceNet.getName(),
                driverPin,
                alternativeDriverCellName,
                alternativeNetName,
                alternativeDriverPin,
                sinkGroups,
                clusterPolicy,
                repairMode,
                recoveredOriginalSinks,
                sourceIsBroadControl,
                ecotoolsPrecondition,
                plannerScoreComponents
            ),
            sinkGroupMover
        );
        return mutation.tacticResult;
    }

    public static EquivalentDriverMutationResult applyEquivalentDriverRewireToDesign(
        Design design,
        EquivalentDriverPlanData planData,
        SinkGroupMover sinkGroupMover
    ) {
        String replicationType = planData == null
            ? "equivalent_driver_rewire_v1"
            : planData.replicationType;
        String sourceNetName = planData == null ? "" : planData.sourceNetName;
        boolean sourceIsBroadControl = planData != null && planData.sourceIsBroadControl;
        if (planData == null) {
            return EquivalentDriverMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNetName,
                sourceIsBroadControl,
                "equivalent-driver plan data unavailable"
            );
        }
        if (planData.ecotoolsPrecondition != null) {
            return EquivalentDriverMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNetName,
                sourceIsBroadControl,
                planData.ecotoolsPrecondition
            );
        }
        Cell sourceCell = design == null ? null : design.getCell(planData.sourceCellName);
        Net sourceNet = design == null ? null : design.getNet(planData.sourceNetName);
        if (sourceCell == null || sourceNet == null) {
            return EquivalentDriverMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNetName,
                sourceIsBroadControl,
                "equivalent-driver source cell/net unavailable in target design"
            );
        }
        EquivalentDriverCandidate equivalent = resolveEquivalentDriverCandidate(
            design,
            sourceCell,
            sourceNet,
            planData.alternativeDriverCellName,
            planData.alternativeNetName,
            planData.alternativeDriverPin
        );
        if (equivalent == null) {
            return EquivalentDriverMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNetName,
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
            return EquivalentDriverMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNetName,
                sourceIsBroadControl,
                "equivalent-driver proof became heuristic rather than structural"
            );
        }
        List<String> sourceSinkPinsBefore = sitePinNames(sourceNet.getSinkPins());
        List<String> alternativeSinkPinsBefore = sitePinNames(equivalent.alternativeNet.getSinkPins());
        Map<String, List<String>> plannedReassignment = plannedEquivalentSinkReassignment(
            planData.sinkGroups,
            planData.driverPin,
            equivalent.driverPin
        );
        if (sinkGroupMover == null) {
            return EquivalentDriverMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNetName,
                sourceIsBroadControl,
                "equivalent-driver sink group mover unavailable"
            );
        }
        sinkGroupMover.move(design, planData.sinkGroups, "alternative", equivalent.alternativeNet.getName());
        sinkGroupMover.move(design, planData.sinkGroups, "replica_0", equivalent.alternativeNet.getName());
        Map<String, String> driverByGroup = new LinkedHashMap<>();
        driverByGroup.put("original", planData.driverPin);
        driverByGroup.put("alternative", equivalent.driverPin);
        driverByGroup.put("replica_0", equivalent.driverPin);
        List<Map<String, Object>> boundaryPins = equivalentBoundaryPins(
            design,
            sourceCell,
            equivalent.alternativeCell
        );
        PostMutationEvidence evidence = postMutationEvidenceForDrivers(
            design,
            planData.recoveredOriginalSinks,
            driverByGroup,
            planData.clusterPolicy,
            boundaryPins.isEmpty()
                ? "equivalent-driver boundary input equivalence is unavailable"
                : null
        );
        List<String> sourceSinkPinsAfter = sitePinNames(sourceNet.getSinkPins());
        List<String> alternativeSinkPinsAfter = sitePinNames(equivalent.alternativeNet.getSinkPins());
        List<String> changedNets = uniqueStrings(List.of(sourceNet.getName(), equivalent.alternativeNet.getName()));
        Map<String, Object> changedObjects = changedObjectScope(
            sourceNet.getName(),
            equivalent.alternativeNet.getName()
        );
        Map<String, Object> repairScope = repairScope(
            planData.repairMode,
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
                planData.driverPin,
                equivalent,
                structuralProof,
                boundaryPins,
                plannedReassignment,
                evidence.sinkRepartition,
                alternativeSinkPinsBefore,
                alternativeSinkPinsAfter,
                changedObjects,
                repairScope,
                planData.plannerScoreComponents
            )
        );
        TacticMutationResult tacticResult = new TacticMutationResult(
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
            changedNets,
            evidence.originalSinks,
            evidence.sinkPartition,
            evidence.sinkRepartition,
            boundaryPins,
            proof,
            "equivalent_driver",
            evidenceError
        );
        return new EquivalentDriverMutationResult(
            tacticResult,
            sourceSinkPinsBefore,
            sourceSinkPinsAfter,
            alternativeSinkPinsBefore,
            alternativeSinkPinsAfter,
            evidence.sinkRepartition,
            planData.driverPin,
            equivalent.driverPin,
            changedNets,
            List.of(),
            originalSinkReassignmentProblem(planData.recoveredOriginalSinks, evidence.sinkRepartition)
        );
    }

    public static EquivalentDriverIndex buildEquivalentDriverIndex(Design design) {
        return EquivalentDriverIndex.build(design);
    }

    public static EquivalentDriverIndex buildEquivalentDriverIndex(
        Design design,
        LogicalNetIndex logicalNetIndex
    ) {
        return EquivalentDriverIndex.build(design, logicalNetIndex);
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

    public static EquivalentDriverScore scoreCandidate(
        Cell sourceCell,
        Net sourceNet,
        RecoveredSinkSet recovered,
        String criticalSinkPin,
        EquivalentDriverCandidate equivalent,
        SinkPartitionPlan partition,
        int maxChangedNets
    ) {
        int recoveredFanout = recovered == null ? 0 : recovered.logicalPins.size();
        int physicalFanout = sourceNet == null || sourceNet.getSinkPins() == null
            ? 0
            : sourceNet.getSinkPins().size();
        int sourceFanout = Math.max(1, Math.max(recoveredFanout, physicalFanout));
        int movedSinkCount = partition == null ? 0 : partition.replicaGroupPins.size();
        boolean criticalSinkMoved = partition != null && partition.criticalSinkMovedToReplica();
        double sourceFanoutReduction = boundedRatio(movedSinkCount, sourceFanout);
        SitePoint sourcePoint = SitePoint.fromCell(sourceCell);
        SitePoint alternativePoint = SitePoint.fromCell(
            equivalent == null ? null : equivalent.alternativeCell
        );
        SiteCentroid movedCentroid = centroidPoint(
            partition == null ? List.of() : partition.replicaGroupPins,
            recovered == null ? Map.of() : recovered.sinkSiteEvidence
        );
        SitePoint criticalPoint = criticalSinkPoint(recovered, criticalSinkPin);
        double sourceRouteSpanReduction = sourceRouteSpanReduction(
            sourcePoint,
            alternativePoint,
            recovered,
            partition
        );
        double alternativeDriverDistanceBenefit = criticalSinkMoved
            ? distanceReductionBenefit(sourcePoint, alternativePoint, criticalPoint)
            : 0.0;
        double movedClusterDistanceBenefit = movedCentroid.hasValue()
            ? distanceReductionBenefit(sourcePoint, alternativePoint, movedCentroid)
            : 0.0;
        int alternativeFanoutBefore = equivalent == null || equivalent.alternativeNet == null
            || equivalent.alternativeNet.getSinkPins() == null
                ? 0
                : equivalent.alternativeNet.getSinkPins().size();
        int alternativePipCount = equivalent == null || equivalent.alternativeNet == null
            || equivalent.alternativeNet.getPIPs() == null
                ? 0
                : equivalent.alternativeNet.getPIPs().size();
        int sourcePipCount = sourceNet == null || sourceNet.getPIPs() == null
            ? 0
            : sourceNet.getPIPs().size();
        int alternativePostMoveFanout = alternativeFanoutBefore + movedSinkCount;
        double alternativeNetFanoutGrowthPenalty = boundedRatio(
            movedSinkCount,
            Math.max(1, alternativePostMoveFanout)
        );
        double changedNetCost = boundedRatio(2, Math.max(1, maxChangedNets));
        double structuralProofTier = 1.0;
        List<String> softFlags = new ArrayList<>();
        if (!criticalSinkMoved) {
            softFlags.add("critical_sink_not_moved_load_relief_only");
        }
        if (criticalSinkMoved && alternativeDriverDistanceBenefit <= 0.0) {
            softFlags.add("alternative_driver_not_closer_to_critical_sink");
        }
        if (alternativeNetFanoutGrowthPenalty >= 0.5) {
            softFlags.add("alternative_net_fanout_growth_high");
        }
        double score =
            0.22 * sourceFanoutReduction
                + 0.20 * Math.max(0.0, sourceRouteSpanReduction)
                + 0.18 * (criticalSinkMoved ? 1.0 : 0.0)
                + 0.18 * Math.max(0.0, alternativeDriverDistanceBenefit)
                + 0.08 * Math.max(0.0, movedClusterDistanceBenefit)
                + 0.10 * structuralProofTier
                - 0.12 * alternativeNetFanoutGrowthPenalty
                - 0.04 * changedNetCost;
        score = roundedScore(score);
        Map<String, Object> components = new LinkedHashMap<>();
        putPlannerAdmissionEvidence(
            components,
            softFlags.isEmpty() ? PlannerAdmissionTier.VIVADO_ELIGIBLE : PlannerAdmissionTier.MODEL_ELIGIBLE,
            "",
            softFlags,
            softFlags.isEmpty() ? "" : "equivalent_driver_soft_scored_candidate"
        );
        components.put("planner_score", score);
        components.put(
            "equivalent_driver_ranker_policy",
            "bounded_scored_equivalent_driver_v1+two_net_repartition_destination_burden_v1"
        );
        components.put("equivalent_driver_source_fanout", sourceFanout);
        components.put("equivalent_driver_recovered_logical_sink_count", recoveredFanout);
        components.put("source_fanout_reduction", roundedScore(sourceFanoutReduction));
        components.put("source_route_span_reduction", roundedScore(sourceRouteSpanReduction));
        components.put("critical_sink_moved_to_alternative", criticalSinkMoved);
        components.put("critical_sink_moved_to_replica", criticalSinkMoved);
        components.put(
            "alternative_driver_distance_benefit",
            roundedScore(alternativeDriverDistanceBenefit)
        );
        components.put(
            "moved_cluster_distance_benefit",
            roundedScore(movedClusterDistanceBenefit)
        );
        components.put("alternative_net_fanout_before", alternativeFanoutBefore);
        components.put("alternative_net_fanout_growth_count", movedSinkCount);
        components.put(
            "alternative_net_fanout_growth_penalty",
            roundedScore(alternativeNetFanoutGrowthPenalty)
        );
        components.put("changed_net_cost", roundedScore(changedNetCost));
        components.put("structural_proof_tier", structuralProofTier);
        components.put("structural_proof_method", "same_lut_init_and_inputs_v1");
        components.put(
            "equivalent_driver_two_net_ranker_policy",
            "two_net_repartition_destination_burden_v1"
        );
        components.put("equivalent_driver_current_wiring_baseline_score", 0.0);
        components.put("equivalent_driver_current_wiring_candidate_present", true);
        components.put("equivalent_driver_destination_existing_sink_count", alternativeFanoutBefore);
        components.put("equivalent_driver_destination_existing_pip_count", alternativePipCount);
        components.put("equivalent_driver_destination_post_move_sink_count", alternativePostMoveFanout);
        components.put("equivalent_driver_destination_route_tree_pip_count", alternativePipCount);
        components.put("equivalent_driver_source_route_tree_pip_count", sourcePipCount);
        components.put(
            "equivalent_driver_destination_victim_regression_status",
            "unavailable_pre_apply_no_mutated_route_tree"
        );
        components.put(
            "equivalent_driver_destination_victim_evidence_role",
            "burden_ordering_not_signoff"
        );
        components.put("moved_sink_count", movedSinkCount);
        components.put("selected_replica_count", 0);
        components.put(
            "equivalent_driver_partition_key",
            partition == null ? "" : partition.partitionKey()
        );
        components.put("changed_cell_count", 0);
        components.put("changed_net_count", 2);
        return new EquivalentDriverScore(
            score,
            criticalSinkMoved,
            movedSinkCount,
            components
        );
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
            } else if (
                "equivalent_driver_no_gain_diagnosis".equals(entry.getKey())
                    && value instanceof Map<?, ?>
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

    private static String originalSinkReassignmentProblem(
        RecoveredSinkSet recoveredOriginalSinks,
        Map<String, List<String>> sinkRepartition
    ) {
        if (recoveredOriginalSinks == null || recoveredOriginalSinks.logicalPins == null) {
            return "equivalent-driver recovered original sinks unavailable";
        }
        Map<String, Integer> seen = new LinkedHashMap<>();
        if (sinkRepartition != null) {
            for (List<String> pins : sinkRepartition.values()) {
                if (pins == null) {
                    continue;
                }
                for (String pin : pins) {
                    if (pin != null && !pin.isEmpty()) {
                        seen.put(pin, seen.getOrDefault(pin, 0) + 1);
                    }
                }
            }
        }
        for (String pin : recoveredOriginalSinks.logicalPins) {
            int count = seen.getOrDefault(pin, 0);
            if (count == 0) {
                return "equivalent-driver original sink lost after rewire: " + pin;
            }
            if (count > 1) {
                return "equivalent-driver original sink duplicated after rewire: " + pin;
            }
        }
        return null;
    }

    private static String stringOrEmpty(String value) {
        return value == null ? "" : value;
    }

    private static List<SinkGroup> copySinkGroups(List<SinkGroup> sinkGroups) {
        if (sinkGroups == null) {
            return List.of();
        }
        List<SinkGroup> copy = new ArrayList<>();
        for (SinkGroup group : sinkGroups) {
            if (group != null) {
                copy.add(new SinkGroup(group.groupId, uniqueStrings(group.sinkPins)));
            }
        }
        return copy;
    }

    private static List<String> preservedPins(List<String> before, List<String> after) {
        List<String> beforePins = uniqueStrings(before);
        List<String> afterPins = uniqueStrings(after);
        List<String> preserved = new ArrayList<>();
        for (String pin : beforePins) {
            if (afterPins.contains(pin)) {
                preserved.add(pin);
            }
        }
        return preserved;
    }

    private static SitePoint criticalSinkPoint(
        RecoveredSinkSet recovered,
        String criticalSinkPin
    ) {
        if (recovered == null || criticalSinkPin == null || criticalSinkPin.isEmpty()) {
            return SitePoint.empty();
        }
        return SitePoint.fromEvidence(recovered.sinkSiteEvidence.get(criticalSinkPin));
    }

    private static double sourceRouteSpanReduction(
        SitePoint sourcePoint,
        SitePoint alternativePoint,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition
    ) {
        if (recovered == null || partition == null || !sourcePoint.hasValue()) {
            return 0.0;
        }
        double before = maxDistanceToPins(sourcePoint, recovered.logicalPins, recovered.sinkSiteEvidence);
        if (before <= 0.0) {
            return 0.0;
        }
        double originalAfter = maxDistanceToPins(
            sourcePoint,
            partition.originalGroupPins,
            recovered.sinkSiteEvidence
        );
        double movedAfter = alternativePoint.hasValue()
            ? maxDistanceToPins(alternativePoint, partition.replicaGroupPins, recovered.sinkSiteEvidence)
            : before;
        double after = Math.max(originalAfter, movedAfter);
        return (before - after) / before;
    }

    private static double maxDistanceToPins(
        SitePoint point,
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        if (!point.hasValue() || pins == null || sinkSiteEvidence == null) {
            return 0.0;
        }
        double maxDistance = 0.0;
        for (String pin : pins) {
            SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
            SitePoint sinkPoint = SitePoint.fromEvidence(evidence);
            if (sinkPoint.hasValue()) {
                maxDistance = Math.max(maxDistance, point.distanceTo(sinkPoint));
            }
        }
        return maxDistance;
    }

    private static double distanceReductionBenefit(
        SitePoint sourcePoint,
        SitePoint alternativePoint,
        SitePoint sinkPoint
    ) {
        if (!sourcePoint.hasValue() || !alternativePoint.hasValue() || !sinkPoint.hasValue()) {
            return 0.0;
        }
        double sourceDistance = sourcePoint.distanceTo(sinkPoint);
        if (sourceDistance <= 0.0) {
            return 0.0;
        }
        double alternativeDistance = alternativePoint.distanceTo(sinkPoint);
        return (sourceDistance - alternativeDistance) / sourceDistance;
    }

    private static double distanceReductionBenefit(
        SitePoint sourcePoint,
        SitePoint alternativePoint,
        SiteCentroid sinkPoint
    ) {
        if (!sourcePoint.hasValue() || !alternativePoint.hasValue() || !sinkPoint.hasValue()) {
            return 0.0;
        }
        double sourceDistance = sourcePoint.distanceTo(sinkPoint.x, sinkPoint.y);
        if (sourceDistance <= 0.0) {
            return 0.0;
        }
        double alternativeDistance = alternativePoint.distanceTo(sinkPoint.x, sinkPoint.y);
        return (sourceDistance - alternativeDistance) / sourceDistance;
    }

    private static double boundedRatio(double numerator, double denominator) {
        if (!Double.isFinite(numerator) || !Double.isFinite(denominator) || denominator <= 0.0) {
            return 0.0;
        }
        return Math.max(0.0, Math.min(1.0, numerator / denominator));
    }

    private static double roundedScore(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.round(value * 1000000.0) / 1000000.0;
    }

    private static String structuralKey(Design design, Cell cell) {
        return structuralKey(design, cell, null);
    }

    private static String structuralKey(
        Design design,
        Cell cell,
        LogicalNetIndex logicalNetIndex
    ) {
        if (design == null || cell == null || !LutCellReplication.isSupportedLutCell(cell)) {
            return "";
        }
        if (logicalNetIndex != null) {
            return logicalNetIndex.equivalentDriverStructuralKey(cell);
        }
        String init = lutInit(cell);
        if (init == null || init.isEmpty()) {
            return "";
        }
        Map<String, String> inputNetByPin = connectedLutInputNetByPin(design, cell);
        if (inputNetByPin.isEmpty()) {
            return "";
        }
        return structuralKey(cell.getType(), init, inputNetByPin);
    }

    private static String structuralKey(
        String primitiveType,
        String init,
        Map<String, String> inputNetByPin
    ) {
        List<String> entries = new ArrayList<>();
        for (Map.Entry<String, String> entry : inputNetByPin.entrySet()) {
            entries.add(entry.getKey() + "=" + entry.getValue());
        }
        entries.sort(String::compareTo);
        return primitiveType + "|" + init + "|" + String.join(";", entries);
    }

    public static final class EquivalentDriverIndex {
        private final Map<String, List<EquivalentDriverCandidate>> candidatesByStructuralKey;
        private final LogicalNetIndex logicalNetIndex;
        private final Map<String, Object> logicalConnectivityCacheSummary;

        private EquivalentDriverIndex(
            Map<String, List<EquivalentDriverCandidate>> candidatesByStructuralKey,
            LogicalNetIndex logicalNetIndex
        ) {
            this.candidatesByStructuralKey = candidatesByStructuralKey == null
                ? Map.of()
                : candidatesByStructuralKey;
            this.logicalNetIndex = logicalNetIndex;
            this.logicalConnectivityCacheSummary = logicalNetIndex == null
                ? Map.of()
                : logicalNetIndex.logicalConnectivityCacheSummary();
        }

        public static EquivalentDriverIndex build(Design design) {
            return build(design, null);
        }

        public static EquivalentDriverIndex build(
            Design design,
            LogicalNetIndex logicalNetIndex
        ) {
            Map<String, List<EquivalentDriverCandidate>> byKey = new LinkedHashMap<>();
            LogicalNetIndex effectiveLogicalNetIndex = logicalNetIndex == null
                ? LogicalNetIndex.build(design)
                : logicalNetIndex;
            if (design == null) {
                return new EquivalentDriverIndex(byKey, effectiveLogicalNetIndex);
            }
            for (Cell cell : design.getCells()) {
                if (cell == null || !LutCellReplication.isSupportedLutCell(cell)) {
                    continue;
                }
                String key = structuralKey(design, cell, effectiveLogicalNetIndex);
                if (key.isEmpty()) {
                    continue;
                }
                String outputPin = effectiveLogicalNetIndex.supportedLutOutputPinName(cell);
                String netName = effectiveLogicalNetIndex.supportedLutOutputNetName(cell);
                Net outputNet = netName == null ? null : design.getNet(netName);
                if (outputNet == null) {
                    continue;
                }
                byKey.computeIfAbsent(key, ignored -> new ArrayList<>()).add(
                    new EquivalentDriverCandidate(cell, outputNet, cell.getName() + "/" + outputPin)
                );
            }
            for (List<EquivalentDriverCandidate> candidates : byKey.values()) {
                candidates.sort(EquivalentDriverCandidate::compareDeterministic);
            }
            return new EquivalentDriverIndex(byKey, effectiveLogicalNetIndex);
        }

        public List<EquivalentDriverCandidate> candidatesFor(
            Design design,
            Cell sourceCell,
            Net sourceNet,
            int maxCandidates
        ) {
            String key = structuralKey(design, sourceCell, logicalNetIndex);
            if (key.isEmpty()) {
                return List.of();
            }
            List<EquivalentDriverCandidate> indexed = candidatesByStructuralKey.get(key);
            if (indexed == null || indexed.isEmpty()) {
                return List.of();
            }
            int limit = Math.max(1, maxCandidates);
            List<EquivalentDriverCandidate> candidates = new ArrayList<>();
            for (EquivalentDriverCandidate candidate : indexed) {
                if (candidate == null || candidate.alternativeCell == null) {
                    continue;
                }
                if (sourceCell != null && candidate.alternativeCell.getName().equals(sourceCell.getName())) {
                    continue;
                }
                if (equivalentAlternativeNetSafetyError(sourceNet, candidate.alternativeNet) != null) {
                    continue;
                }
                candidates.add(candidate);
                if (candidates.size() >= limit) {
                    break;
                }
            }
            return candidates;
        }

        public int candidateKeyCount() {
            return candidatesByStructuralKey.size();
        }

        public Map<String, Object> logicalConnectivityCacheSummary() {
            if (logicalNetIndex != null) {
                return logicalNetIndex.logicalConnectivityCacheSummary();
            }
            return new LinkedHashMap<>(logicalConnectivityCacheSummary);
        }
    }

    public static final class EquivalentDriverPlanData {
        public final String replicationType;
        public final String sourceCellName;
        public final String sourceNetName;
        public final String driverPin;
        public final String alternativeDriverCellName;
        public final String alternativeNetName;
        public final String alternativeDriverPin;
        public final List<SinkGroup> sinkGroups;
        public final String clusterPolicy;
        public final String repairMode;
        public final RecoveredSinkSet recoveredOriginalSinks;
        public final boolean sourceIsBroadControl;
        public final String ecotoolsPrecondition;
        public final Map<String, Object> plannerScoreComponents;

        public EquivalentDriverPlanData(
            String replicationType,
            String sourceCellName,
            String sourceNetName,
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
            Map<String, Object> plannerScoreComponents
        ) {
            this.replicationType = replicationType == null || replicationType.isEmpty()
                ? "equivalent_driver_rewire_v1"
                : replicationType;
            this.sourceCellName = stringOrEmpty(sourceCellName);
            this.sourceNetName = stringOrEmpty(sourceNetName);
            this.driverPin = stringOrEmpty(driverPin);
            this.alternativeDriverCellName = stringOrEmpty(alternativeDriverCellName);
            this.alternativeNetName = stringOrEmpty(alternativeNetName);
            this.alternativeDriverPin = stringOrEmpty(alternativeDriverPin);
            this.sinkGroups = copySinkGroups(sinkGroups);
            this.clusterPolicy = stringOrEmpty(clusterPolicy);
            this.repairMode = stringOrEmpty(repairMode);
            this.recoveredOriginalSinks = recoveredOriginalSinks;
            this.sourceIsBroadControl = sourceIsBroadControl;
            this.ecotoolsPrecondition = ecotoolsPrecondition;
            this.plannerScoreComponents = plannerScoreComponents == null
                ? Map.of()
                : new LinkedHashMap<>(plannerScoreComponents);
        }
    }

    public static final class EquivalentDriverMutationResult {
        public final TacticMutationResult tacticResult;
        public final List<String> sourceSinkPinsBefore;
        public final List<String> sourceSinkPinsAfter;
        public final List<String> alternativeSinkPinsBefore;
        public final List<String> alternativeSinkPinsAfter;
        public final List<String> movedSinksOnAlternativeNet;
        public final List<String> unmovedSinksOnSourceNet;
        public final List<String> preservedExistingAlternativeSinks;
        public final boolean duplicateOrLostOriginalSink;
        public final String duplicateOrLostOriginalSinkReason;
        public final int sourceFanoutBefore;
        public final int sourceFanoutAfter;
        public final int alternativeFanoutBefore;
        public final int alternativeFanoutAfter;
        public final List<String> changedCells;
        public final List<String> changedNets;

        private EquivalentDriverMutationResult(
            TacticMutationResult tacticResult,
            List<String> sourceSinkPinsBefore,
            List<String> sourceSinkPinsAfter,
            List<String> alternativeSinkPinsBefore,
            List<String> alternativeSinkPinsAfter,
            Map<String, List<String>> actualSinkRepartition,
            String sourceDriverPin,
            String alternativeDriverPin,
            List<String> changedNets,
            List<String> changedCells,
            String duplicateOrLostOriginalSinkReason
        ) {
            this.tacticResult = tacticResult;
            this.sourceSinkPinsBefore = uniqueStrings(sourceSinkPinsBefore);
            this.sourceSinkPinsAfter = uniqueStrings(sourceSinkPinsAfter);
            this.alternativeSinkPinsBefore = uniqueStrings(alternativeSinkPinsBefore);
            this.alternativeSinkPinsAfter = uniqueStrings(alternativeSinkPinsAfter);
            this.movedSinksOnAlternativeNet = actualSinkRepartition == null
                ? List.of()
                : uniqueStrings(actualSinkRepartition.getOrDefault(alternativeDriverPin, List.of()));
            this.unmovedSinksOnSourceNet = actualSinkRepartition == null
                ? List.of()
                : uniqueStrings(actualSinkRepartition.getOrDefault(sourceDriverPin, List.of()));
            this.preservedExistingAlternativeSinks = preservedPins(
                this.alternativeSinkPinsBefore,
                this.alternativeSinkPinsAfter
            );
            this.duplicateOrLostOriginalSinkReason = duplicateOrLostOriginalSinkReason;
            this.duplicateOrLostOriginalSink = duplicateOrLostOriginalSinkReason != null
                && !duplicateOrLostOriginalSinkReason.isEmpty();
            this.sourceFanoutBefore = this.sourceSinkPinsBefore.size();
            this.sourceFanoutAfter = this.sourceSinkPinsAfter.size();
            this.alternativeFanoutBefore = this.alternativeSinkPinsBefore.size();
            this.alternativeFanoutAfter = this.alternativeSinkPinsAfter.size();
            this.changedCells = uniqueStrings(changedCells);
            this.changedNets = uniqueStrings(changedNets);
        }

        private static EquivalentDriverMutationResult incompleteEvidence(
            Design design,
            String replicationType,
            String sourceNetName,
            boolean sourceIsBroadControl,
            String evidenceError
        ) {
            TacticMutationResult result = TacticMutationResult.incompleteEvidence(
                design,
                replicationType,
                sourceNetName,
                sourceIsBroadControl,
                evidenceError
            );
            return new EquivalentDriverMutationResult(
                result,
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                Map.of(),
                "",
                "",
                List.of(sourceNetName),
                List.of(),
                evidenceError
            );
        }
    }

    public static final class EquivalentDriverScore {
        public final double plannerScore;
        public final boolean criticalSinkMoved;
        public final int movedSinkCount;
        public final Map<String, Object> components;

        private EquivalentDriverScore(
            double plannerScore,
            boolean criticalSinkMoved,
            int movedSinkCount,
            Map<String, Object> components
        ) {
            this.plannerScore = plannerScore;
            this.criticalSinkMoved = criticalSinkMoved;
            this.movedSinkCount = movedSinkCount;
            this.components = components == null ? Map.of() : components;
        }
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

        private static int compareDeterministic(
            EquivalentDriverCandidate left,
            EquivalentDriverCandidate right
        ) {
            int cellCompare = stringOrEmpty(left.alternativeCell.getName()).compareTo(
                stringOrEmpty(right.alternativeCell.getName())
            );
            if (cellCompare != 0) {
                return cellCompare;
            }
            int netCompare = stringOrEmpty(left.alternativeNet.getName()).compareTo(
                stringOrEmpty(right.alternativeNet.getName())
            );
            return netCompare != 0
                ? netCompare
                : stringOrEmpty(left.driverPin).compareTo(stringOrEmpty(right.driverPin));
        }
    }
}
