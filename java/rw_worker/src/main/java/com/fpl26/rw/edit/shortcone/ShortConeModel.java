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
    public final String rootOutputPinName;
    public final String rootOutputNetName;
    public final List<Map<String, Object>> cellSummaries;
    public final String discoveryStatus;
    public final Map<String, Object> rejectionEvidence;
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
        this(
            rootCellName,
            cellsByName,
            topologicalOrder,
            internalEdges,
            boundaryInputNetByPin,
            coneNetNames,
            depth,
            "",
            "",
            List.of(),
            "proven",
            Map.of()
        );
    }

    public ShortConeModel(
        String rootCellName,
        Map<String, Cell> cellsByName,
        List<String> topologicalOrder,
        List<ShortConeEdge> internalEdges,
        Map<String, String> boundaryInputNetByPin,
        Set<String> coneNetNames,
        int depth,
        String rootOutputPinName,
        String rootOutputNetName,
        List<Map<String, Object>> cellSummaries,
        String discoveryStatus,
        Map<String, Object> rejectionEvidence
    ) {
        this.rootCellName = rootCellName;
        this.cellsByName = new LinkedHashMap<>(cellsByName);
        this.topologicalOrder = new ArrayList<>(topologicalOrder);
        this.internalEdges = new ArrayList<>(internalEdges);
        this.boundaryInputNetByPin = new LinkedHashMap<>(boundaryInputNetByPin);
        this.coneNetNames = new LinkedHashSet<>(coneNetNames);
        this.depth = depth;
        this.rootOutputPinName = rootOutputPinName == null ? "" : rootOutputPinName;
        this.rootOutputNetName = rootOutputNetName == null ? "" : rootOutputNetName;
        this.cellSummaries = copyMapList(cellSummaries);
        this.discoveryStatus = discoveryStatus == null || discoveryStatus.isEmpty()
            ? "proven"
            : discoveryStatus;
        this.rejectionEvidence = new LinkedHashMap<>(
            rejectionEvidence == null ? Map.of() : rejectionEvidence
        );
        this.evidenceError = null;
    }

    private ShortConeModel(String rootCellName, String evidenceError) {
        this(rootCellName, evidenceError, Map.of());
    }

    private ShortConeModel(
        String rootCellName,
        String evidenceError,
        Map<String, Object> rejectionEvidence
    ) {
        this.rootCellName = rootCellName;
        this.cellsByName = Map.of();
        this.topologicalOrder = List.of();
        this.internalEdges = List.of();
        this.boundaryInputNetByPin = Map.of();
        this.coneNetNames = Set.of();
        this.depth = 0;
        this.rootOutputPinName = "";
        this.rootOutputNetName = "";
        this.cellSummaries = List.of();
        this.discoveryStatus = "rejected";
        this.rejectionEvidence = new LinkedHashMap<>(
            rejectionEvidence == null ? Map.of() : rejectionEvidence
        );
        this.evidenceError = evidenceError;
    }

    public static ShortConeModel error(String rootCellName, String evidenceError) {
        return new ShortConeModel(rootCellName, evidenceError);
    }

    public static ShortConeModel error(
        String rootCellName,
        String evidenceError,
        Map<String, Object> rejectionEvidence
    ) {
        return new ShortConeModel(rootCellName, evidenceError, rejectionEvidence);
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

    public Map<String, List<Map<String, Object>>> internalNetGraph() {
        Map<String, List<Map<String, Object>>> graph = new LinkedHashMap<>();
        for (ShortConeEdge edge : internalEdges) {
            graph.computeIfAbsent(edge.netName, ignored -> new ArrayList<>()).add(edge.toMap());
        }
        return graph;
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
        extras.put("cone_root_output_pin", rootCellName + "/" + rootOutputPinName);
        extras.put("cone_root_output_net", rootOutputNetName);
        extras.put("cone_cells", cellNames());
        extras.put("cone_nets", coneNetNames());
        extras.put("cone_topological_order", topologicalCellNames());
        extras.put("cone_boundary_inputs", new ArrayList<>(boundaryInputNetByPin.keySet()));
        extras.put("cone_boundary_input_nets", boundaryInputNetByPin);
        extras.put("cone_boundary_input_pin_net_map", boundaryInputNetByPin);
        extras.put("cone_internal_connectivity", internalConnectivity());
        extras.put("cone_internal_net_graph", internalNetGraph());
        extras.put("cone_cell_summaries", copyMapList(cellSummaries));
        extras.put("cone_discovery_status", discoveryStatus);
        extras.put("cone_discovery_rejection_evidence", new LinkedHashMap<>(rejectionEvidence));
        return extras;
    }

    private static List<Map<String, Object>> copyMapList(List<Map<String, Object>> maps) {
        List<Map<String, Object>> copy = new ArrayList<>();
        if (maps == null) {
            return copy;
        }
        for (Map<String, Object> map : maps) {
            copy.add(new LinkedHashMap<>(map));
        }
        return copy;
    }
}
