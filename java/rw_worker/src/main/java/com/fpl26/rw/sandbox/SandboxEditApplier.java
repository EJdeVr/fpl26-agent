package com.fpl26.rw.sandbox;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.Unisim;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.eco.ECOTools;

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

        for (NetCreateOp op : plan.netCreates()) {
            if (op.netName().isEmpty()) {
                continue;
            }
            if (design.getNet(op.netName()) == null) {
                design.createNet(op.netName());
            }
            changedNets.add(op.netName());
        }

        for (CellCloneOp op : plan.cellClones()) {
            Cell source = requiredCell(design, op.sourceCellName());
            String primitiveType = op.primitiveType().isEmpty()
                ? source.getType()
                : op.primitiveType();
            Cell clone = design.getCell(op.cloneCellName());
            if (clone == null) {
                clone = design.createCell(op.cloneCellName(), Unisim.valueOf(primitiveType));
            }
            for (Map.Entry<String, String> entry : op.propertyOverrides().entrySet()) {
                clone.addProperty(entry.getKey(), entry.getValue());
            }
            changedCells.add(clone.getName());
        }

        for (CellPlaceOp op : plan.cellPlacements()) {
            Cell cell = requiredCell(design, op.cellName());
            Site site = design.getDevice().getSite(op.siteName());
            if (site == null) {
                throw new IllegalArgumentException("sandbox placement site unavailable: " + op.siteName());
            }
            BEL bel = site.getBEL(op.belName());
            if (bel == null) {
                throw new IllegalArgumentException("sandbox placement BEL unavailable: " + op.belName());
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
            connectPin(design, op.cellName(), op.pinName(), op.netName());
            changedCells.add(op.cellName());
            changedNets.add(op.netName());
            changedSinks.add(op.cellName() + "/" + op.pinName());
        }

        for (SinkMoveOp op : plan.sinkMoves()) {
            String logicalPin = op.sinkCellName() + "/" + op.sinkPinName();
            if (op.sinkCellName().isEmpty() || op.sinkPinName().isEmpty()) {
                continue;
            }
            ECOTools.disconnectNetPath(design, List.of(logicalPin));
            connectPin(design, op.sinkCellName(), op.sinkPinName(), op.targetNetName());
            changedCells.add(op.sinkCellName());
            if (!op.sourceNetName().isEmpty()) {
                changedNets.add(op.sourceNetName());
            }
            changedNets.add(op.targetNetName());
            changedSinks.add(logicalPin);
        }

        for (NetUnrouteOp op : plan.netUnroutes()) {
            Net net = requiredNet(design, op.netName());
            net.unroute();
            changedNets.add(op.netName());
        }

        return new ApplySummary(changedCells.size(), changedNets.size(), changedSinks.size());
    }

    private static void connectPin(
        Design design,
        String cellName,
        String pinName,
        String netName
    ) {
        Cell cell = requiredCell(design, cellName);
        Net net = requiredNet(design, netName);
        ECOTools.connectNet(design, cell, pinName, net);
    }

    private static Cell requiredCell(Design design, String cellName) {
        Cell cell = cellName == null || cellName.isEmpty() ? null : design.getCell(cellName);
        if (cell == null) {
            throw new IllegalArgumentException("sandbox cell unavailable: " + cellName);
        }
        return cell;
    }

    private static Net requiredNet(Design design, String netName) {
        Net net = netName == null || netName.isEmpty() ? null : design.getNet(netName);
        if (net == null) {
            throw new IllegalArgumentException("sandbox net unavailable: " + netName);
        }
        return net;
    }

    public record ApplySummary(int changedCells, int changedNets, int changedSinks) {
    }
}
