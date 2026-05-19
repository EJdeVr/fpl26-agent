package com.fpl26.rw.sandbox;

import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.fpl26.rw.edit.ff.FfControlledCloneApplier;
import com.fpl26.rw.edit.ff.FfControlledCloneApplier.ControlledFfCloneResult;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.design.Unisim;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.eco.ECOTools;
import com.xilinx.rapidwright.eco.FanOutOptimization;
import com.xilinx.rapidwright.edif.EDIFCell;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class SandboxEditApplier {
    private SandboxEditApplier() {
    }

    public static ApplySummary apply(Design design, SandboxEditPlan plan) {
        if (design == null) {
            throw new IllegalArgumentException("sandbox edit requires a design");
        }
        if (plan == null) {
            return new ApplySummary(0, 0, 0);
        }
        Set<String> changedCells = new LinkedHashSet<>();
        Set<String> changedNets = new LinkedHashSet<>();
        Set<String> changedSinks = new LinkedHashSet<>();
        Map<String, CellPlaceOp> placementsByCell = new LinkedHashMap<>();
        for (CellPlaceOp op : plan.cellPlacements()) {
            if (!op.cellName().isEmpty()) {
                placementsByCell.putIfAbsent(op.cellName(), op);
            }
        }
        Set<String> placedByCloneCreation = new LinkedHashSet<>();

        for (NetCreateOp op : plan.netCreates()) {
            if (op.netName().isEmpty()) {
                continue;
            }
            if (design.getNet(op.netName()) == null) {
                design.createNet(op.netName());
            }
            changedNets.add(op.netName());
        }

        for (NetFanoutCutOp op : plan.netFanoutCuts()) {
            applyNetFanoutCut(design, op, changedCells, changedNets);
        }

        for (ControlledFfCloneOp op : plan.controlledFfClones()) {
            applyControlledFfClone(design, op, changedCells, changedNets, changedSinks);
        }

        for (CellCloneOp op : plan.cellClones()) {
            Cell source = requiredCell(design, op.sourceCellName());
            String primitiveType = op.primitiveType().isEmpty()
                ? source.getType()
                : op.primitiveType();
            Cell clone = design.getCell(op.cloneCellName());
            if (clone == null) {
                CellPlaceOp placement = placementsByCell.get(op.cloneCellName());
                if (placement == null) {
                    clone = design.createCell(op.cloneCellName(), Unisim.valueOf(primitiveType));
                } else {
                    Site site = requiredSite(design, placement.siteName());
                    BEL bel = requiredBel(site, placement.belName());
                    clone = design.createAndPlaceCell(
                        sourceEdifParentCell(source),
                        op.cloneCellName(),
                        Unisim.valueOf(primitiveType),
                        site,
                        bel
                    );
                    placedByCloneCreation.add(op.cloneCellName());
                }
            }
            if (shouldCopySourcePinMappings(primitiveType)) {
                copySourcePinMappings(source, clone);
            }
            copyCommonSourceProperties(source, clone);
            for (Map.Entry<String, String> entry : op.propertyOverrides().entrySet()) {
                clone.addProperty(entry.getKey(), entry.getValue());
            }
            changedCells.add(clone.getName());
        }

        for (CellPlaceOp op : plan.cellPlacements()) {
            if (placedByCloneCreation.contains(op.cellName())) {
                continue;
            }
            Cell cell = requiredCell(design, op.cellName());
            if (op.siteName().equals(cell.getSiteName()) && op.belName().equals(cell.getBELName())) {
                continue;
            }
            Site site = requiredSite(design, op.siteName());
            BEL bel = requiredBel(site, op.belName());
            if (cell.getSiteInst() != null) {
                cell.unplace();
            }
            if (!design.placeCell(cell, site, bel, op.pinMappings())) {
                throw new IllegalStateException(
                    "sandbox placement failed: " + op.cellName() + " -> " + op.siteName() + "/" + op.belName()
                );
            }
            changedCells.add(op.cellName());
        }

        for (PinDisconnectOp op : plan.pinDisconnects()) {
            if (op.cellName().isEmpty() || op.pinName().isEmpty()) {
                continue;
            }
            ECOTools.disconnectNetPath(design, List.of(op.logicalPinPath()));
            changedCells.add(op.cellName());
            changedSinks.add(op.logicalPinPath());
        }

        for (PinConnectOp op : plan.pinConnects()) {
            connectReplicaPin(design, op.cellName(), op.pinName(), op.netName());
            changedCells.add(op.cellName());
            changedNets.add(op.netName());
            changedSinks.add(op.cellName() + "/" + op.pinName());
        }

        applySinkMoves(design, plan.sinkMoves(), changedCells, changedNets, changedSinks);

        for (NetUnrouteOp op : plan.netUnroutes()) {
            Net net = requiredNet(design, op.netName());
            net.unroute();
            changedNets.add(op.netName());
        }

        return new ApplySummary(changedCells.size(), changedNets.size(), changedSinks.size());
    }

    private static void applyControlledFfClone(
        Design design,
        ControlledFfCloneOp op,
        Set<String> changedCells,
        Set<String> changedNets,
        Set<String> changedSinks
    ) {
        if (op == null || op.sourceNetName().isEmpty() || op.sourceCellName().isEmpty()) {
            return;
        }
        Net sourceNet = requiredNet(design, op.sourceNetName());
        Cell sourceCell = requiredCell(design, op.sourceCellName());
        ControlledFfCloneResult result = FfControlledCloneApplier.applyControlledFfCloneReplication(
            design,
            sourceNet,
            sourceCell,
            op.replicationType(),
            op.sourceCellName(),
            op.sourceNetName(),
            op.driverPin(),
            op.selectedReplicaCount(),
            op.clusterPolicy(),
            op.placementTargets(),
            op.sinkGroups(),
            op.recoveredOriginalSinks(),
            true,
            SandboxEditApplier::moveSinkGroupToNet
        );
        changedCells.addAll(result.replicaCells);
        changedNets.addAll(result.changedNets);
        for (SinkGroup group : op.sinkGroups()) {
            if (group == null || "original".equals(group.groupId)) {
                continue;
            }
            for (String sinkPin : group.sinkPins) {
                if (sinkPin != null && !sinkPin.isEmpty()) {
                    changedSinks.add(sinkPin);
                }
            }
        }
        if (result.evidenceError != null && !result.evidenceError.isEmpty()) {
            throw new IllegalStateException(
                "controlled FF sandbox apply evidence failed: " + result.evidenceError
            );
        }
    }

    private static void moveSinkGroupToNet(
        Design design,
        List<SinkGroup> sinkGroups,
        String groupId,
        String targetNetName
    ) {
        if (sinkGroups == null || sinkGroups.isEmpty()) {
            return;
        }
        List<SinkMoveOp> moves = new ArrayList<>();
        for (SinkGroup group : sinkGroups) {
            if (group == null || !group.groupId.equals(groupId)) {
                continue;
            }
            for (String logicalPin : group.sinkPins) {
                LogicalPinParts pin = LogicalPinParts.from(logicalPin);
                if (pin == null) {
                    throw new IllegalArgumentException("cannot parse sink pin: " + logicalPin);
                }
                moves.add(new SinkMoveOp(pin.cellName, pin.pinName, "", targetNetName));
            }
        }
        applySinkMoves(design, moves, new LinkedHashSet<>(), new LinkedHashSet<>(), new LinkedHashSet<>());
    }

    private static void applyNetFanoutCut(
        Design design,
        NetFanoutCutOp op,
        Set<String> changedCells,
        Set<String> changedNets
    ) {
        if (op == null || op.sourceNetName().isEmpty()) {
            return;
        }
        Set<String> beforeCells = cellNameSet(design);
        Set<String> beforeNets = netNameSet(design);
        Net sourceNet = requiredNet(design, op.sourceNetName());
        FanOutOptimization.cutFanOutOfRoutedNet(
            design,
            sourceNet,
            op.splitDriverCount(),
            op.onlyUseEmptySites()
        );
        changedCells.addAll(newNames(cellNameSet(design), beforeCells));
        changedNets.add(op.sourceNetName());
        changedNets.addAll(newNames(netNameSet(design), beforeNets));
    }

    private static void connectReplicaPin(
        Design design,
        String cellName,
        String pinName,
        String netName
    ) {
        Cell cell = requiredCell(design, cellName);
        Net net = requiredNet(design, netName);
        String existingNet = connectedNetNameStrict(cell, pinName);
        if (netName.equals(existingNet)) {
            return;
        }
        net.connect(cell, pinName);
    }

    private static void applySinkMoves(
        Design design,
        List<SinkMoveOp> moves,
        Set<String> changedCells,
        Set<String> changedNets,
        Set<String> changedSinks
    ) {
        Map<String, List<String>> pinsByTargetNet = new LinkedHashMap<>();
        Map<String, Set<String>> sourceNetsByTargetNet = new LinkedHashMap<>();
        for (SinkMoveOp op : moves) {
            if (op.sinkCellName().isEmpty() || op.sinkPinName().isEmpty()) {
                continue;
            }
            String logicalPin = op.sinkCellName() + "/" + op.sinkPinName();
            pinsByTargetNet
                .computeIfAbsent(op.targetNetName(), ignored -> new ArrayList<>())
                .add(logicalPin);
            sourceNetsByTargetNet
                .computeIfAbsent(op.targetNetName(), ignored -> new LinkedHashSet<>())
                .add(op.sourceNetName());
            changedCells.add(op.sinkCellName());
            changedNets.add(op.targetNetName());
            changedSinks.add(logicalPin);
        }
        for (Map.Entry<String, List<String>> entry : pinsByTargetNet.entrySet()) {
            String targetNetName = entry.getKey();
            if (targetNetName == null || targetNetName.isEmpty() || entry.getValue().isEmpty()) {
                continue;
            }
            requiredNet(design, targetNetName);
            Map<Net, Set<SitePinInst>> deferredRemovals = new LinkedHashMap<>();
            ECOTools.disconnectNetPath(design, entry.getValue(), deferredRemovals);
            ECOTools.connectNet(
                design,
                List.of(targetNetName + " " + String.join(" ", entry.getValue())),
                deferredRemovals
            );
            for (String sourceNet : sourceNetsByTargetNet.getOrDefault(targetNetName, Set.of())) {
                if (sourceNet != null && !sourceNet.isEmpty()) {
                    changedNets.add(sourceNet);
                }
            }
        }
    }

    private static boolean shouldCopySourcePinMappings(String primitiveType) {
        return primitiveType != null && primitiveType.toUpperCase().contains("LUT");
    }

    private static Cell requiredCell(Design design, String cellName) {
        Cell cell = cellName == null || cellName.isEmpty() ? null : design.getCell(cellName);
        if (cell == null) {
            throw new IllegalArgumentException("sandbox cell unavailable: " + cellName);
        }
        return cell;
    }

    private static Site requiredSite(Design design, String siteName) {
        Site site = design.getDevice().getSite(siteName);
        if (site == null) {
            throw new IllegalArgumentException("sandbox placement site unavailable: " + siteName);
        }
        return site;
    }

    private static BEL requiredBel(Site site, String belName) {
        BEL bel = site.getBEL(belName);
        if (bel == null) {
            throw new IllegalArgumentException("sandbox placement BEL unavailable: " + belName);
        }
        return bel;
    }

    private static Net requiredNet(Design design, String netName) {
        Net net = netName == null || netName.isEmpty() ? null : design.getNet(netName);
        if (net == null) {
            throw new IllegalArgumentException("sandbox net unavailable: " + netName);
        }
        return net;
    }

    private static String connectedNetNameStrict(Cell cell, String logicalPinName) {
        if (cell == null || cell.getSiteInst() == null) {
            return "";
        }
        try {
            String siteWire = cell.getSiteWireNameFromLogicalPin(logicalPinName);
            if (siteWire == null || siteWire.isEmpty()) {
                return "";
            }
            Net net = cell.getSiteInst().getNetFromSiteWire(siteWire);
            return net == null || net.getName() == null ? "" : net.getName();
        } catch (RuntimeException exc) {
            return "";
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

    private static void copySourcePinMappings(Cell source, Cell clone) {
        if (source == null || clone == null) {
            return;
        }
        for (Map.Entry<String, String> entry : source.getPinMappingsP2L().entrySet()) {
            clone.addPinMapping(entry.getKey(), entry.getValue());
        }
    }

    private static void copyCommonSourceProperties(Cell source, Cell clone) {
        if (source == null || clone == null) {
            return;
        }
        for (String propertyName : List.of(
            "INIT",
            "IS_C_INVERTED",
            "IS_CLK_INVERTED",
            "IS_D_INVERTED",
            "IS_CE_INVERTED",
            "IS_R_INVERTED",
            "IS_S_INVERTED",
            "IS_CLR_INVERTED",
            "IS_PRE_INVERTED",
            "SRVAL"
        )) {
            String value = source.getPropertyValueString(propertyName);
            if (value != null && !value.isEmpty()) {
                clone.addProperty(propertyName, value);
            }
        }
    }

    private record LogicalPinParts(String cellName, String pinName) {
        private static LogicalPinParts from(String logicalPin) {
            if (logicalPin == null || logicalPin.isEmpty()) {
                return null;
            }
            int slash = logicalPin.lastIndexOf('/');
            if (slash <= 0 || slash >= logicalPin.length() - 1) {
                return null;
            }
            return new LogicalPinParts(
                logicalPin.substring(0, slash),
                logicalPin.substring(slash + 1)
            );
        }
    }

    private static Set<String> cellNameSet(Design design) {
        Set<String> names = new LinkedHashSet<>();
        if (design != null) {
            for (Cell cell : design.getCells()) {
                if (cell != null && cell.getName() != null) {
                    names.add(cell.getName());
                }
            }
        }
        return names;
    }

    private static Set<String> netNameSet(Design design) {
        Set<String> names = new LinkedHashSet<>();
        if (design != null) {
            for (Net net : design.getNets()) {
                if (net != null && net.getName() != null) {
                    names.add(net.getName());
                }
            }
        }
        return names;
    }

    private static Set<String> newNames(Set<String> after, Set<String> before) {
        Set<String> names = new LinkedHashSet<>(after);
        names.removeAll(before);
        return names;
    }

    public record ApplySummary(int changedCells, int changedNets, int changedSinks) {
    }
}
