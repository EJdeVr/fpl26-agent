package com.fpl26.rw.edit.shortcone;

import com.fpl26.rw.edit.LogicalNetIndex;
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
    private final LogicalNetIndex logicalNetIndex;
    private final int maxConeCells;
    private final int maxConeDepth;
    private final Map<String, Cell> coneCells = new LinkedHashMap<>();
    private final List<String> topologicalOrder = new ArrayList<>();
    private final List<ShortConeEdge> internalEdges = new ArrayList<>();
    private final Map<String, String> boundaryInputNetByPin = new LinkedHashMap<>();
    private final Set<String> coneNetNames = new LinkedHashSet<>();
    private final Set<String> visiting = new LinkedHashSet<>();
    private final Map<String, Integer> depthByCell = new LinkedHashMap<>();
    private final Map<String, Object> rejectionEvidence = new LinkedHashMap<>();
    private String evidenceError;

    public ShortConeBuilder(
        Design design,
        Cell rootCell,
        Net rootOutputNet,
        int maxConeCells,
        int maxConeDepth
    ) {
        this(
            design,
            rootCell,
            rootOutputNet,
            LogicalNetIndex.build(design),
            maxConeCells,
            maxConeDepth
        );
    }

    public ShortConeBuilder(
        Design design,
        Cell rootCell,
        Net rootOutputNet,
        LogicalNetIndex logicalNetIndex,
        int maxConeCells,
        int maxConeDepth
    ) {
        this.design = design;
        this.rootCell = rootCell;
        this.rootOutputNet = rootOutputNet;
        this.logicalNetIndex = logicalNetIndex == null
            ? LogicalNetIndex.build(design)
            : logicalNetIndex;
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

    public static ShortConeModel discover(
        Design design,
        Cell rootCell,
        Net rootOutputNet,
        LogicalNetIndex logicalNetIndex,
        int maxConeCells,
        int maxConeDepth
    ) {
        return new ShortConeBuilder(
            design,
            rootCell,
            rootOutputNet,
            logicalNetIndex,
            maxConeCells,
            maxConeDepth
        ).discover();
    }

    public ShortConeModel discover() {
        if (!LutCellReplication.isSupportedLutCell(rootCell)) {
            return error(
                rootCell == null ? "" : rootCell.getName(),
                "unsupported_root_primitive",
                "short-cone root is not a supported LUT"
            );
        }
        if (rootOutputNet == null || rootOutputNet.getName() == null) {
            return error(
                rootCell.getName(),
                "missing_root_output_net",
                "short-cone root output net is unavailable"
            );
        }
        String rootOutputPin = logicalNetIndex.outputPinForCellNet(
            rootCell.getName(),
            rootOutputNet.getName()
        );
        if (rootOutputPin == null || rootOutputPin.isEmpty()) {
            rootOutputPin = "O";
        }
        coneNetNames.add(rootOutputNet.getName());
        int depth = visit(rootCell, 1);
        if (evidenceError == null && boundaryInputNetByPin.isEmpty()) {
            reject(
                "missing_boundary_input_proof",
                "short-cone boundary input proof is unavailable"
            );
        }
        if (evidenceError != null) {
            return ShortConeModel.error(rootCell.getName(), evidenceError, rejectionEvidence);
        }
        return new ShortConeModel(
            rootCell.getName(),
            coneCells,
            topologicalOrder,
            internalEdges,
            boundaryInputNetByPin,
            coneNetNames,
            depth,
            rootOutputPin,
            rootOutputNet.getName(),
            cellSummaries(),
            "proven",
            Map.of()
        );
    }

    private int visit(Cell cell, int currentDepth) {
        if (evidenceError != null) {
            return 0;
        }
        String cellName = cell.getName();
        Integer knownDepth = depthByCell.get(cellName);
        if (knownDepth != null) {
            return knownDepth;
        }
        if (visiting.contains(cellName)) {
            reject(
                "combinational_cycle",
                "short-cone contains a combinational cycle at " + cellName
            );
            return 0;
        }
        visiting.add(cellName);
        if (!coneCells.containsKey(cellName)) {
            coneCells.put(cellName, cell);
            if (coneCells.size() > maxConeCells) {
                reject("max_cone_cells_exceeded", "short-cone exceeds max_cone_cells");
                visiting.remove(cellName);
                return 0;
            }
        }
        int maxInputDepth = 0;
        for (String pinName : LutCellReplication.connectedLutInputPinNames(design, cell)) {
            String inputNetName = connectedNetNameStrict(design, cellName, pinName);
            Net inputNet = inputNetName == null ? null : design.getNet(inputNetName);
            if (inputNet == null) {
                reject(
                    "missing_input_net",
                    "short-cone input net is unavailable for "
                        + cellName
                        + "/"
                        + pinName
                );
                break;
            }
            coneNetNames.add(inputNet.getName());
            LogicalNetIndex.DriverLookup driver = logicalNetIndex.driverForNet(inputNet.getName());
            if (driver.ambiguous()) {
                Map<String, Object> evidence = new LinkedHashMap<>();
                evidence.put("net", inputNet.getName());
                evidence.put("logical_output_drivers", driver.ambiguityEvidence());
                evidence.put("sink_pin", cellName + "/" + pinName);
                reject(
                    "ambiguous_logical_drivers",
                    "short-cone input net has ambiguous drivers: " + inputNet.getName(),
                    evidence
                );
                break;
            }
            if (!driver.supportedLutDriver()) {
                String unsafeBoundaryReason = unsafeShortConeBoundaryNetReason(
                    inputNet,
                    cellName + "/" + pinName
                );
                if (unsafeBoundaryReason != null) {
                    reject("unsafe_boundary_net", unsafeBoundaryReason, driver.driverEvidence());
                    break;
                }
                boundaryInputNetByPin.put(cellName + "/" + pinName, inputNet.getName());
                continue;
            }
            Cell upstreamCell = driver.driverCell();
            if (visiting.contains(upstreamCell.getName())) {
                reject(
                    "combinational_cycle",
                    "short-cone contains a combinational cycle at " + upstreamCell.getName()
                );
                break;
            }
            if (!coneCells.containsKey(upstreamCell.getName())
                && coneCells.size() + 1 > maxConeCells) {
                reject("max_cone_cells_exceeded", "short-cone exceeds max_cone_cells");
                break;
            }
            int nextDepth = currentDepth + 1;
            if (nextDepth > maxConeDepth) {
                Map<String, Object> evidence = new LinkedHashMap<>();
                evidence.put("current_cell", cellName);
                evidence.put("sink_pin", cellName + "/" + pinName);
                evidence.put("input_net", inputNet.getName());
                evidence.put("upstream_cell", upstreamCell.getName());
                evidence.put("next_depth", nextDepth);
                evidence.put("max_cone_depth", maxConeDepth);
                reject(
                    "max_cone_depth_exceeded",
                    "short-cone exceeds max_cone_depth",
                    evidence
                );
                break;
            }
            int upstreamDepth = visit(upstreamCell, nextDepth);
            if (evidenceError != null) {
                break;
            }
            maxInputDepth = Math.max(maxInputDepth, upstreamDepth);
            internalEdges.add(new ShortConeEdge(
                upstreamCell.getName(),
                driver.outputPinName(),
                inputNet.getName(),
                cellName,
                pinName
            ));
        }
        visiting.remove(cellName);
        int depth = maxInputDepth + 1;
        if (evidenceError == null && depth > maxConeDepth) {
            reject("max_cone_depth_exceeded", "short-cone exceeds max_cone_depth");
        }
        depthByCell.put(cellName, depth);
        if (!topologicalOrder.contains(cellName)) {
            topologicalOrder.add(cellName);
        }
        return depth;
    }

    private List<Map<String, Object>> cellSummaries() {
        List<Map<String, Object>> summaries = new ArrayList<>();
        for (String cellName : topologicalOrder) {
            Cell cell = coneCells.get(cellName);
            if (cell != null) {
                summaries.add(logicalNetIndex.cellSummary(cell));
            }
        }
        return summaries;
    }

    private ShortConeModel error(String rootCellName, String reason, String message) {
        reject(reason, message);
        return ShortConeModel.error(rootCellName, message, rejectionEvidence);
    }

    private void reject(String reason, String message) {
        reject(reason, message, Map.of());
    }

    private void reject(String reason, String message, Map<String, Object> evidence) {
        if (evidenceError == null) {
            evidenceError = message;
        }
        rejectionEvidence.putIfAbsent("status", "rejected");
        rejectionEvidence.putIfAbsent("reason", reason);
        rejectionEvidence.putIfAbsent("message", message);
        if (evidence != null && !evidence.isEmpty()) {
            rejectionEvidence.putIfAbsent("evidence", evidence);
        }
    }
}
