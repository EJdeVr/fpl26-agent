package com.fpl26.rw.edit.shortcone;

import com.xilinx.rapidwright.design.Cell;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class ShortConeModel {
    public final String rootCellName;
    public final Map<String, Cell> cellsByName;
    public final List<String> topologicalOrder;
    public final List<ShortConeEdge> internalEdges;
    public final Map<String, String> boundaryInputNetByPin;
    public final Set<String> coneNetNames;
    public final int depth;
    public final String evidenceError;

    public ShortConeModel(
        String rootCellName,
        Map<String, Cell> cellsByName,
        List<String> topologicalOrder,
        List<ShortConeEdge> internalEdges,
        Map<String, String> boundaryInputNetByPin,
        Set<String> coneNetNames,
        int depth
    ) {
        this.rootCellName = rootCellName;
        this.cellsByName = new LinkedHashMap<>(cellsByName);
        this.topologicalOrder = new ArrayList<>(topologicalOrder);
        this.internalEdges = new ArrayList<>(internalEdges);
        this.boundaryInputNetByPin = new LinkedHashMap<>(boundaryInputNetByPin);
        this.coneNetNames = new LinkedHashSet<>(coneNetNames);
        this.depth = depth;
        this.evidenceError = null;
    }

    private ShortConeModel(String rootCellName, String evidenceError) {
        this.rootCellName = rootCellName;
        this.cellsByName = Map.of();
        this.topologicalOrder = List.of();
        this.internalEdges = List.of();
        this.boundaryInputNetByPin = Map.of();
        this.coneNetNames = Set.of();
        this.depth = 0;
        this.evidenceError = evidenceError;
    }

    public static ShortConeModel error(String rootCellName, String evidenceError) {
        return new ShortConeModel(rootCellName, evidenceError);
    }

    public int cellCount() {
        return cellsByName.size();
    }

    public List<String> cellNames() {
        return new ArrayList<>(cellsByName.keySet());
    }

    public List<Cell> topologicalCells() {
        List<Cell> cells = new ArrayList<>();
        for (String cellName : topologicalOrder) {
            Cell cell = cellsByName.get(cellName);
            if (cell != null) {
                cells.add(cell);
            }
        }
        return cells;
    }

    public List<String> topologicalCellNames() {
        return new ArrayList<>(topologicalOrder);
    }

    public int topologicalIndex(String cellName) {
        int index = topologicalOrder.indexOf(cellName);
        return index < 0 ? 0 : index;
    }

    public List<String> coneNetNames() {
        return new ArrayList<>(coneNetNames);
    }

    public List<Map<String, Object>> internalConnectivity() {
        List<Map<String, Object>> connectivity = new ArrayList<>();
        for (ShortConeEdge edge : internalEdges) {
            connectivity.add(edge.toMap());
        }
        return connectivity;
    }

    public Map<String, List<ShortConeEdge>> edgesByNet() {
        Map<String, List<ShortConeEdge>> edges = new LinkedHashMap<>();
        for (ShortConeEdge edge : internalEdges) {
            edges.computeIfAbsent(edge.netName, ignored -> new ArrayList<>()).add(edge);
        }
        return edges;
    }

    public Map<String, Object> selectedObjectExtras() {
        Map<String, Object> extras = new LinkedHashMap<>();
        extras.put("cone_root", rootCellName);
        extras.put("cone_cell_count", cellCount());
        extras.put("cone_depth", depth);
        extras.put("cone_cells", cellNames());
        extras.put("cone_nets", coneNetNames());
        extras.put("cone_boundary_inputs", new ArrayList<>(boundaryInputNetByPin.keySet()));
        extras.put("cone_boundary_input_nets", boundaryInputNetByPin);
        extras.put("cone_internal_connectivity", internalConnectivity());
        return extras;
    }
}
