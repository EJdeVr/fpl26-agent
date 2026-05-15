package com.fpl26.rw.edit;

import com.fpl26.rw.edit.lut.LutCellReplication;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.BoundaryEvidence.pinLooksLikeOutputDriver;
import static com.fpl26.rw.edit.BoundaryEvidence.possibleOutputDriverLogicalPins;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.SinkRecovery.replicationSinkLogicalPins;
import static com.fpl26.rw.edit.lut.LutCellReplication.logicalPinMapping;
import static com.fpl26.rw.edit.lut.LutCellReplication.lutInit;
import static com.fpl26.rw.edit.lut.LutCellReplication.lutInputPinNames;

public final class LogicalNetIndex {
    public static final String CONNECTIVITY_CACHE_POLICY =
        "logical_pin_net_cache_planning_pass_v1";
    public static final String STRUCTURAL_KEY_CACHE_POLICY =
        "equivalent_driver_lut_structural_key_from_logical_index_v1";

    private final Design design;
    private final Map<String, List<LogicalOutputDriver>> outputDriversByNet =
        new LinkedHashMap<>();
    private final Map<String, Set<String>> outputDriverCellsByNet =
        new LinkedHashMap<>();
    private final Map<String, List<String>> sinkPinsByNet = new LinkedHashMap<>();
    private final Map<String, Map<String, String>> supportedLutOutputPinMappingByCell =
        new LinkedHashMap<>();
    private final Map<String, Map<String, String>> connectedNetByCellPin =
        new LinkedHashMap<>();
    private final Map<String, Map<String, String>> supportedLutInputNetByCell =
        new LinkedHashMap<>();
    private final Map<String, String> supportedLutStructuralKeyByCell =
        new LinkedHashMap<>();
    private final Map<String, List<Map<String, Object>>> ambiguityEvidenceByNet =
        new LinkedHashMap<>();
    private int logicalConnectivityCacheHits = 0;
    private int logicalConnectivityCacheMisses = 0;
    private int equivalentDriverStructuralKeyCacheHits = 0;
    private int equivalentDriverStructuralKeyCacheMisses = 0;

    private LogicalNetIndex(Design design) {
        this.design = design;
        indexDesign(design);
    }

    public static LogicalNetIndex build(Design design) {
        return new LogicalNetIndex(design);
    }

    private void indexDesign(Design design) {
        if (design == null) {
            return;
        }
        for (Cell cell : design.getCells()) {
            indexCell(cell);
        }
        for (Map.Entry<String, List<LogicalOutputDriver>> entry : outputDriversByNet.entrySet()) {
            if (entry.getValue().size() > 1) {
                ambiguityEvidenceByNet.put(entry.getKey(), driverEvidence(entry.getValue()));
            }
        }
    }

    private void indexCell(Cell cell) {
        if (cell == null || cell.getName() == null || cell.getName().isEmpty()) {
            return;
        }
        boolean supportedLut = LutCellReplication.isSupportedLutCell(cell);
        if (supportedLut) {
            supportedLutOutputPinMappingByCell.put(
                cell.getName(),
                supportedLutOutputPinMapping(cell)
            );
        }
        for (String outputPin : possibleOutputDriverLogicalPins(cell)) {
            String netName = connectedNetName(cell.getName(), outputPin);
            if (netName == null || netName.isEmpty()) {
                continue;
            }
            addLogicalOutputDriver(
                netName,
                new LogicalOutputDriver(
                    cell,
                    outputPin,
                    supportedLut,
                    supportedLutOutputPinMappingByCell.getOrDefault(cell.getName(), Map.of())
                )
            );
        }
        for (String sinkPin : replicationSinkLogicalPins(cell)) {
            if (pinLooksLikeOutputDriver(sinkPin)) {
                continue;
            }
            String netName = connectedNetName(cell.getName(), sinkPin);
            if (netName == null || netName.isEmpty()) {
                continue;
            }
            sinkPinsByNet.computeIfAbsent(netName, ignored -> new ArrayList<>())
                .add(cell.getName() + "/" + sinkPin);
        }
    }

    private void addLogicalOutputDriver(String netName, LogicalOutputDriver driver) {
        Set<String> cells = outputDriverCellsByNet.computeIfAbsent(
            netName,
            ignored -> new LinkedHashSet<>()
        );
        if (!cells.add(driver.cellName())) {
            return;
        }
        outputDriversByNet.computeIfAbsent(netName, ignored -> new ArrayList<>()).add(driver);
    }

    public DriverLookup driverForNet(String netName) {
        List<LogicalOutputDriver> drivers = outputDriversByNet.getOrDefault(netName, List.of());
        if (drivers.size() > 1) {
            return DriverLookup.ambiguous(netName, ambiguityEvidence(netName));
        }
        if (drivers.isEmpty()) {
            return DriverLookup.boundary(netName);
        }
        LogicalOutputDriver driver = drivers.get(0);
        if (!driver.supportedLut) {
            return DriverLookup.unsupportedBoundary(netName, driver);
        }
        return DriverLookup.supported(netName, driver);
    }

    public String outputPinForCellNet(String cellName, String netName) {
        for (LogicalOutputDriver driver : outputDriversByNet.getOrDefault(netName, List.of())) {
            if (driver.cellName().equals(cellName)) {
                return driver.outputPinName;
            }
        }
        return "";
    }

    public List<String> sinkPinsForNet(String netName) {
        return uniqueStrings(sinkPinsByNet.getOrDefault(netName, List.of()));
    }

    public Map<String, String> supportedLutOutputPinMapping(String cellName) {
        return new LinkedHashMap<>(
            supportedLutOutputPinMappingByCell.getOrDefault(cellName, Map.of())
        );
    }

    public String connectedNetName(String cellName, String logicalPinName) {
        if (cellName == null || cellName.isEmpty()
            || logicalPinName == null || logicalPinName.isEmpty()) {
            return null;
        }
        Map<String, String> cachedPins = connectedNetByCellPin.get(cellName);
        if (cachedPins != null && cachedPins.containsKey(logicalPinName)) {
            logicalConnectivityCacheHits++;
            return cachedPins.get(logicalPinName);
        }
        logicalConnectivityCacheMisses++;
        String netName = connectedNetNameStrict(design, cellName, logicalPinName);
        if (netName != null && !netName.isEmpty()) {
            connectedNetByCellPin.computeIfAbsent(cellName, ignored -> new LinkedHashMap<>())
                .put(logicalPinName, netName);
        }
        return netName;
    }

    public Map<String, String> supportedLutInputNetByPin(Cell cell) {
        if (cell == null || cell.getName() == null || cell.getName().isEmpty()
            || !LutCellReplication.isSupportedLutCell(cell)) {
            return Map.of();
        }
        String cellName = cell.getName();
        Map<String, String> cached = supportedLutInputNetByCell.get(cellName);
        if (cached != null) {
            return new LinkedHashMap<>(cached);
        }
        Map<String, String> inputNetByPin = new LinkedHashMap<>();
        for (String pinName : lutInputPinNames()) {
            String netName = connectedNetName(cellName, pinName);
            if (netName != null) {
                inputNetByPin.put(pinName, netName);
            }
        }
        supportedLutInputNetByCell.put(cellName, inputNetByPin);
        return new LinkedHashMap<>(inputNetByPin);
    }

    public String supportedLutOutputNetName(Cell cell) {
        if (cell == null || cell.getName() == null || cell.getName().isEmpty()
            || !LutCellReplication.isSupportedLutCell(cell)) {
            return null;
        }
        return connectedNetName(cell.getName(), supportedLutOutputPinName(cell));
    }

    public String supportedLutOutputPinName(Cell cell) {
        return "O";
    }

    public String equivalentDriverStructuralKey(Cell cell) {
        if (cell == null || cell.getName() == null || cell.getName().isEmpty()) {
            return "";
        }
        String cellName = cell.getName();
        if (supportedLutStructuralKeyByCell.containsKey(cellName)) {
            equivalentDriverStructuralKeyCacheHits++;
            return supportedLutStructuralKeyByCell.getOrDefault(cellName, "");
        }
        equivalentDriverStructuralKeyCacheMisses++;
        String key = buildEquivalentDriverStructuralKey(cell);
        supportedLutStructuralKeyByCell.put(cellName, key);
        return key;
    }

    public Map<String, Object> logicalConnectivityCacheSummary() {
        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("logical_connectivity_cache_policy", CONNECTIVITY_CACHE_POLICY);
        summary.put("logical_connectivity_cache_hits", logicalConnectivityCacheHits);
        summary.put("logical_connectivity_cache_misses", logicalConnectivityCacheMisses);
        summary.put("equivalent_driver_structural_key_cache_policy", STRUCTURAL_KEY_CACHE_POLICY);
        summary.put(
            "equivalent_driver_structural_key_cache_hits",
            equivalentDriverStructuralKeyCacheHits
        );
        summary.put(
            "equivalent_driver_structural_key_cache_misses",
            equivalentDriverStructuralKeyCacheMisses
        );
        return summary;
    }

    public List<Map<String, Object>> ambiguityEvidence(String netName) {
        return copyMapList(ambiguityEvidenceByNet.getOrDefault(netName, List.of()));
    }

    public Map<String, Object> cellSummary(Cell cell) {
        Map<String, Object> summary = new LinkedHashMap<>();
        if (cell == null) {
            return summary;
        }
        String cellName = cell.getName();
        summary.put("cell", cellName);
        summary.put("primitive_type", cell.getType());
        summary.put("site", cell.getSiteName());
        summary.put("bel", cell.getBELName());
        summary.put("init", lutInit(cell));
        summary.put("logical_pin_mapping", logicalPinMapping(cell));
        summary.put("supported_lut_input_net_by_pin", supportedLutInputNetByPin(cell));
        summary.put(
            "supported_lut_output_pin_mapping",
            supportedLutOutputPinMapping(cellName)
        );
        return summary;
    }

    private String buildEquivalentDriverStructuralKey(Cell cell) {
        if (!LutCellReplication.isSupportedLutCell(cell)) {
            return "";
        }
        String init = lutInit(cell);
        if (init == null || init.isEmpty()) {
            return "";
        }
        Map<String, String> inputNetByPin = supportedLutInputNetByPin(cell);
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

    private static Map<String, String> supportedLutOutputPinMapping(Cell cell) {
        Map<String, String> mapping = new LinkedHashMap<>();
        for (Map.Entry<String, String> entry : logicalPinMapping(cell).entrySet()) {
            if (pinLooksLikeOutputDriver(entry.getValue())) {
                mapping.put(entry.getKey(), entry.getValue());
            }
        }
        if (mapping.isEmpty()) {
            for (String outputPin : possibleOutputDriverLogicalPins(cell)) {
                if (pinLooksLikeOutputDriver(outputPin)) {
                    mapping.put(outputPin, outputPin);
                }
            }
        }
        return mapping;
    }

    private static List<Map<String, Object>> driverEvidence(
        Collection<LogicalOutputDriver> drivers
    ) {
        List<Map<String, Object>> evidence = new ArrayList<>();
        for (LogicalOutputDriver driver : drivers) {
            evidence.add(driver.toMap());
        }
        return evidence;
    }

    private static List<Map<String, Object>> copyMapList(List<Map<String, Object>> maps) {
        List<Map<String, Object>> copy = new ArrayList<>();
        for (Map<String, Object> map : maps) {
            copy.add(new LinkedHashMap<>(map));
        }
        return copy;
    }

    private static List<String> uniqueStrings(Collection<String> values) {
        List<String> unique = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || !seen.add(value)) {
                continue;
            }
            unique.add(value);
        }
        return unique;
    }

    public static final class DriverLookup {
        private final String netName;
        private final LogicalOutputDriver driver;
        private final boolean ambiguous;
        private final List<Map<String, Object>> ambiguityEvidence;

        private DriverLookup(
            String netName,
            LogicalOutputDriver driver,
            boolean ambiguous,
            List<Map<String, Object>> ambiguityEvidence
        ) {
            this.netName = netName;
            this.driver = driver;
            this.ambiguous = ambiguous;
            this.ambiguityEvidence = copyMapList(ambiguityEvidence);
        }

        public static DriverLookup supported(String netName, LogicalOutputDriver driver) {
            return new DriverLookup(netName, driver, false, List.of());
        }

        public static DriverLookup unsupportedBoundary(
            String netName,
            LogicalOutputDriver driver
        ) {
            return new DriverLookup(netName, driver, false, List.of());
        }

        public static DriverLookup boundary(String netName) {
            return new DriverLookup(netName, null, false, List.of());
        }

        public static DriverLookup ambiguous(
            String netName,
            List<Map<String, Object>> ambiguityEvidence
        ) {
            return new DriverLookup(netName, null, true, ambiguityEvidence);
        }

        public boolean ambiguous() {
            return ambiguous;
        }

        public boolean supportedLutDriver() {
            return driver != null && driver.supportedLut;
        }

        public Cell driverCell() {
            return driver == null ? null : driver.cell;
        }

        public String outputPinName() {
            return driver == null ? "" : driver.outputPinName;
        }

        public String netName() {
            return netName;
        }

        public List<Map<String, Object>> ambiguityEvidence() {
            return copyMapList(ambiguityEvidence);
        }

        public Map<String, Object> driverEvidence() {
            return driver == null ? Map.of() : driver.toMap();
        }
    }

    public static final class LogicalOutputDriver {
        private final Cell cell;
        private final String outputPinName;
        private final boolean supportedLut;
        private final Map<String, String> supportedLutOutputPinMapping;

        private LogicalOutputDriver(
            Cell cell,
            String outputPinName,
            boolean supportedLut,
            Map<String, String> supportedLutOutputPinMapping
        ) {
            this.cell = cell;
            this.outputPinName = outputPinName;
            this.supportedLut = supportedLut;
            this.supportedLutOutputPinMapping = new LinkedHashMap<>(
                supportedLutOutputPinMapping
            );
        }

        public String cellName() {
            return cell == null ? "" : cell.getName();
        }

        public Map<String, Object> toMap() {
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("cell", cellName());
            evidence.put("primitive_type", cell == null ? "" : cell.getType());
            evidence.put("output_pin", cellName() + "/" + outputPinName);
            evidence.put("supported_lut_driver", supportedLut);
            evidence.put("site", cell == null ? "" : cell.getSiteName());
            evidence.put("bel", cell == null ? "" : cell.getBELName());
            evidence.put("supported_lut_output_pin_mapping", supportedLutOutputPinMapping);
            return evidence;
        }
    }
}
