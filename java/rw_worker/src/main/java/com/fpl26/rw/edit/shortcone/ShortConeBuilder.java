package com.fpl26.rw.edit.shortcone;

import com.fpl26.rw.edit.lut.LutCellReplication;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.shortcone.ShortConeReplication.unsafeShortConeBoundaryNetReason;

public final class ShortConeBuilder {
    private final Design design;
    private final Cell rootCell;
    private final Net rootOutputNet;
    private final int maxConeCells;
    private final int maxConeDepth;
    private final Map<String, Cell> coneCells = new LinkedHashMap<>();
    private final List<String> topologicalOrder = new ArrayList<>();
    private final List<ShortConeEdge> internalEdges = new ArrayList<>();
    private final Map<String, String> boundaryInputNetByPin = new LinkedHashMap<>();
    private final Set<String> coneNetNames = new LinkedHashSet<>();
    private final Set<String> visiting = new LinkedHashSet<>();
    private final Map<String, Integer> depthByCell = new LinkedHashMap<>();
    private String evidenceError;

    public ShortConeBuilder(
        Design design,
        Cell rootCell,
        Net rootOutputNet,
        int maxConeCells,
        int maxConeDepth
    ) {
        this.design = design;
        this.rootCell = rootCell;
        this.rootOutputNet = rootOutputNet;
        this.maxConeCells = maxConeCells;
        this.maxConeDepth = maxConeDepth;
    }

    public static ShortConeModel discover(
        Design design,
        Cell rootCell,
        Net rootOutputNet,
        int maxConeCells,
        int maxConeDepth
    ) {
        return new ShortConeBuilder(
            design,
            rootCell,
            rootOutputNet,
            maxConeCells,
            maxConeDepth
        ).discover();
    }

    public ShortConeModel discover() {
        if (!LutCellReplication.isSupportedLutCell(rootCell)) {
            return ShortConeModel.error(rootCell == null ? "" : rootCell.getName(),
                "short-cone root is not a supported LUT");
        }
        if (rootOutputNet == null || rootOutputNet.getName() == null) {
            return ShortConeModel.error(rootCell.getName(),
                "short-cone root output net is unavailable");
        }
        coneNetNames.add(rootOutputNet.getName());
        int depth = visit(rootCell);
        if (evidenceError == null && boundaryInputNetByPin.isEmpty()) {
            evidenceError = "short-cone boundary input proof is unavailable";
        }
        if (evidenceError != null) {
            return ShortConeModel.error(rootCell.getName(), evidenceError);
        }
        return new ShortConeModel(
            rootCell.getName(),
            coneCells,
            topologicalOrder,
            internalEdges,
            boundaryInputNetByPin,
            coneNetNames,
            depth
        );
    }

    private int visit(Cell cell) {
        if (evidenceError != null) {
            return 0;
        }
        String cellName = cell.getName();
        Integer knownDepth = depthByCell.get(cellName);
        if (knownDepth != null) {
            return knownDepth;
        }
        if (visiting.contains(cellName)) {
            evidenceError = "short-cone contains a combinational cycle at " + cellName;
            return 0;
        }
        visiting.add(cellName);
        if (!coneCells.containsKey(cellName)) {
            coneCells.put(cellName, cell);
            if (coneCells.size() > maxConeCells) {
                evidenceError = "short-cone exceeds max_cone_cells";
                visiting.remove(cellName);
                return 0;
            }
        }
        int maxInputDepth = 0;
        for (String pinName : LutCellReplication.connectedLutInputPinNames(design, cell)) {
            String inputNetName = connectedNetNameStrict(design, cellName, pinName);
            Net inputNet = inputNetName == null ? null : design.getNet(inputNetName);
            if (inputNet == null) {
                evidenceError = "short-cone input net is unavailable for "
                    + cellName
                    + "/"
                    + pinName;
                break;
            }
            coneNetNames.add(inputNet.getName());
            DriverLookup driver = driverForNet(design, inputNet.getName());
            if (driver.ambiguous) {
                evidenceError = "short-cone input net has ambiguous drivers: "
                    + inputNet.getName();
                break;
            }
            if (driver.driverCell == null) {
                String unsafeBoundaryReason = unsafeShortConeBoundaryNetReason(
                    inputNet,
                    cellName + "/" + pinName
                );
                if (unsafeBoundaryReason != null) {
                    evidenceError = unsafeBoundaryReason;
                    break;
                }
                boundaryInputNetByPin.put(cellName + "/" + pinName, inputNet.getName());
                continue;
            }
            int upstreamDepth = visit(driver.driverCell);
            if (evidenceError != null) {
                break;
            }
            maxInputDepth = Math.max(maxInputDepth, upstreamDepth);
            internalEdges.add(new ShortConeEdge(
                driver.driverCell.getName(),
                "O",
                inputNet.getName(),
                cellName,
                pinName
            ));
        }
        visiting.remove(cellName);
        int depth = maxInputDepth + 1;
        if (evidenceError == null && depth > maxConeDepth) {
            evidenceError = "short-cone exceeds max_cone_depth";
        }
        depthByCell.put(cellName, depth);
        if (!topologicalOrder.contains(cellName)) {
            topologicalOrder.add(cellName);
        }
        return depth;
    }

    private static DriverLookup driverForNet(Design design, String netName) {
        List<Cell> drivers = new ArrayList<>();
        for (Cell candidate : design.getCells()) {
            if (candidate == null || candidate.getName() == null) {
                continue;
            }
            for (String outputPin : List.of("O", "Q")) {
                String drivenNet = connectedNetNameStrict(design, candidate.getName(), outputPin);
                if (netName.equals(drivenNet) && !drivers.contains(candidate)) {
                    drivers.add(candidate);
                }
            }
        }
        if (drivers.size() > 1) {
            return DriverLookup.ambiguous();
        }
        if (drivers.isEmpty()) {
            return DriverLookup.boundary();
        }
        Cell driver = drivers.get(0);
        if (!LutCellReplication.isSupportedLutCell(driver)) {
            return DriverLookup.boundary();
        }
        return DriverLookup.supported(driver);
    }

    private static final class DriverLookup {
        private final Cell driverCell;
        private final boolean ambiguous;

        private DriverLookup(Cell driverCell, boolean ambiguous) {
            this.driverCell = driverCell;
            this.ambiguous = ambiguous;
        }

        private static DriverLookup supported(Cell driverCell) {
            return new DriverLookup(driverCell, false);
        }

        private static DriverLookup boundary() {
            return new DriverLookup(null, false);
        }

        private static DriverLookup ambiguous() {
            return new DriverLookup(null, true);
        }
    }
}
