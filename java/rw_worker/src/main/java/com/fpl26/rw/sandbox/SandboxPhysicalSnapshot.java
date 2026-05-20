package com.fpl26.rw.sandbox;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.PIP;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;

/**
 * Deterministic, compact physical fingerprint of the parts of a RapidWright
 * design that local sandbox edits can change. This is deliberately a physical
 * design diff primitive, not a signoff timing model: it cannot see Vivado-only
 * clock pessimism, uncertainty, constraint exceptions, or unrelated global
 * router side effects.
 */
public final class SandboxPhysicalSnapshot {
    private final Map<String, CellFingerprint> cells;
    private final Map<String, NetFingerprint> nets;
    private final Map<String, String> logicalPinToNet;

    public SandboxPhysicalSnapshot(
        Map<String, CellFingerprint> cells,
        Map<String, NetFingerprint> nets,
        Map<String, String> logicalPinToNet
    ) {
        this.cells = immutableSortedMap(cells);
        this.nets = immutableSortedMap(nets);
        this.logicalPinToNet = immutableSortedStringMap(logicalPinToNet);
    }

    public static SandboxPhysicalSnapshot fromDesign(Design design) {
        if (design == null) {
            return new SandboxPhysicalSnapshot(Map.of(), Map.of(), Map.of());
        }
        Map<String, String> sitePinToLogicalPin = new LinkedHashMap<>();
        Map<String, String> logicalPinToNet = new LinkedHashMap<>();
        Map<String, CellFingerprint> cells = new LinkedHashMap<>();
        for (Cell cell : design.getCells()) {
            if (cell == null || isEmpty(cell.getName())) {
                continue;
            }
            CellFingerprint fingerprint = CellFingerprint.from(cell);
            cells.put(cell.getName(), fingerprint);
            collectLogicalPinConnectivity(cell, sitePinToLogicalPin, logicalPinToNet);
        }

        Map<String, NetFingerprint> nets = new LinkedHashMap<>();
        for (Net net : design.getNets()) {
            if (net == null || isEmpty(net.getName())) {
                continue;
            }
            nets.put(net.getName(), NetFingerprint.from(net, sitePinToLogicalPin));
        }
        return new SandboxPhysicalSnapshot(cells, nets, logicalPinToNet);
    }

    public Map<String, CellFingerprint> cells() {
        return cells;
    }

    public Map<String, NetFingerprint> nets() {
        return nets;
    }

    public Map<String, String> logicalPinToNet() {
        return logicalPinToNet;
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("cell_count", cells.size());
        values.put("net_count", nets.size());
        values.put("logical_pin_to_net_count", logicalPinToNet.size());
        values.put("cell_sample", sample(cells.keySet(), 16));
        values.put("net_sample", sample(nets.keySet(), 16));
        return values;
    }

    private static void collectLogicalPinConnectivity(
        Cell cell,
        Map<String, String> sitePinToLogicalPin,
        Map<String, String> logicalPinToNet
    ) {
        SiteInst siteInst = cell.getSiteInst();
        if (siteInst == null) {
            return;
        }
        for (String logicalPin : logicalPins(cell)) {
            String logicalPinPath = cell.getName() + "/" + logicalPin;
            SitePinInst sitePin = safeSitePinFromLogicalPin(cell, logicalPin);
            if (sitePin != null) {
                sitePinToLogicalPin.putIfAbsent(sitePinIdentity(sitePin), logicalPinPath);
            }
            String siteWire = safeSiteWireName(cell, logicalPin);
            if (!isEmpty(siteWire)) {
                Net net = siteInst.getNetFromSiteWire(siteWire);
                if (net != null && !isEmpty(net.getName())) {
                    logicalPinToNet.put(logicalPinPath, net.getName());
                }
            }
        }
    }

    private static SitePinInst safeSitePinFromLogicalPin(Cell cell, String logicalPin) {
        try {
            return cell.getSitePinFromLogicalPin(logicalPin, List.of());
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static String safeSiteWireName(Cell cell, String logicalPin) {
        try {
            String siteWire = cell.getSiteWireNameFromLogicalPin(logicalPin);
            return siteWire == null ? "" : siteWire;
        } catch (RuntimeException exc) {
            return "";
        }
    }

    private static Set<String> logicalPins(Cell cell) {
        Set<String> pins = new TreeSet<>();
        if (cell == null) {
            return pins;
        }
        try {
            if (cell.getPinMappingsL2P() != null) {
                pins.addAll(cell.getPinMappingsL2P().keySet());
            }
        } catch (RuntimeException ignored) {
        }
        try {
            if (cell.getPinMappingsP2L() != null) {
                pins.addAll(cell.getPinMappingsP2L().values());
            }
        } catch (RuntimeException ignored) {
        }
        return pins;
    }

    private static String logicalOrPhysicalPin(
        SitePinInst pin,
        Map<String, String> sitePinToLogicalPin
    ) {
        String physical = sitePinIdentity(pin);
        if (isEmpty(physical)) {
            return "";
        }
        String logical = sitePinToLogicalPin.get(physical);
        return isEmpty(logical) ? physical : logical;
    }

    private static String sitePinIdentity(SitePinInst pin) {
        if (pin == null) {
            return "";
        }
        String site = pin.getSiteInstName();
        String name = pin.getName();
        if (isEmpty(site) && isEmpty(name)) {
            return "";
        }
        if (isEmpty(site)) {
            return name;
        }
        if (isEmpty(name)) {
            return site;
        }
        return site + "." + name;
    }

    private static List<String> pipNames(Net net) {
        List<String> names = new ArrayList<>();
        if (net == null || net.getPIPs() == null) {
            return names;
        }
        for (PIP pip : net.getPIPs()) {
            if (pip != null) {
                names.add(pip.toString());
            }
        }
        Collections.sort(names);
        return List.copyOf(names);
    }

    private static List<String> pinNames(
        Collection<SitePinInst> pins,
        Map<String, String> sitePinToLogicalPin
    ) {
        List<String> names = new ArrayList<>();
        if (pins != null) {
            for (SitePinInst pin : pins) {
                String name = logicalOrPhysicalPin(pin, sitePinToLogicalPin);
                if (!isEmpty(name)) {
                    names.add(name);
                }
            }
        }
        Collections.sort(names);
        return List.copyOf(names);
    }

    private static <T> List<T> sample(Collection<T> values, int limit) {
        List<T> rows = new ArrayList<>();
        if (values == null || limit <= 0) {
            return rows;
        }
        for (T value : values) {
            if (rows.size() >= limit) {
                break;
            }
            rows.add(value);
        }
        return rows;
    }

    private static boolean isEmpty(String value) {
        return value == null || value.isEmpty();
    }

    private static Map<String, String> immutableSortedStringMap(Map<String, String> values) {
        Map<String, String> sorted = new TreeMap<>();
        if (values != null) {
            for (Map.Entry<String, String> entry : values.entrySet()) {
                if (!isEmpty(entry.getKey())) {
                    sorted.put(entry.getKey(), entry.getValue() == null ? "" : entry.getValue());
                }
            }
        }
        return Collections.unmodifiableMap(new LinkedHashMap<>(sorted));
    }

    private static <T> Map<String, T> immutableSortedMap(Map<String, T> values) {
        Map<String, T> sorted = new TreeMap<>();
        if (values != null) {
            for (Map.Entry<String, T> entry : values.entrySet()) {
                if (!isEmpty(entry.getKey()) && entry.getValue() != null) {
                    sorted.put(entry.getKey(), entry.getValue());
                }
            }
        }
        return Collections.unmodifiableMap(new LinkedHashMap<>(sorted));
    }

    private static List<String> immutableSortedList(Collection<String> values) {
        Set<String> sorted = new TreeSet<>();
        if (values != null) {
            for (String value : values) {
                if (!isEmpty(value)) {
                    sorted.add(value);
                }
            }
        }
        return List.copyOf(sorted);
    }

    private static Map<String, List<String>> immutableSortedListMap(
        Map<String, ? extends Collection<String>> values
    ) {
        Map<String, List<String>> sorted = new TreeMap<>();
        if (values != null) {
            for (Map.Entry<String, ? extends Collection<String>> entry : values.entrySet()) {
                if (!isEmpty(entry.getKey())) {
                    sorted.put(entry.getKey(), immutableSortedList(entry.getValue()));
                }
            }
        }
        return Collections.unmodifiableMap(new LinkedHashMap<>(sorted));
    }

    private static Map<String, String> cellPinMappingsP2L(Cell cell) {
        Map<String, String> values = new LinkedHashMap<>();
        if (cell == null) {
            return values;
        }
        try {
            if (cell.getPinMappingsP2L() != null) {
                values.putAll(cell.getPinMappingsP2L());
            }
        } catch (RuntimeException ignored) {
        }
        return values;
    }

    private static Map<String, List<String>> cellPinMappingsL2P(Cell cell) {
        Map<String, Collection<String>> values = new LinkedHashMap<>();
        if (cell == null) {
            return Map.of();
        }
        try {
            if (cell.getPinMappingsL2P() != null) {
                values.putAll(cell.getPinMappingsL2P());
            }
        } catch (RuntimeException ignored) {
        }
        return immutableSortedListMap(values);
    }

    private static Map<String, String> cellLogicalPinSiteWires(Cell cell) {
        Map<String, String> values = new LinkedHashMap<>();
        for (String logicalPin : logicalPins(cell)) {
            values.put(logicalPin, safeSiteWireName(cell, logicalPin));
        }
        return immutableSortedStringMap(values);
    }

    public record CellFingerprint(
        String name,
        String type,
        String siteName,
        String belName,
        Map<String, List<String>> logicalToPhysicalPins,
        Map<String, String> physicalToLogicalPins,
        Map<String, String> logicalPinSiteWires
    ) {
        public CellFingerprint {
            name = name == null ? "" : name;
            type = type == null ? "" : type;
            siteName = siteName == null ? "" : siteName;
            belName = belName == null ? "" : belName;
            logicalToPhysicalPins = immutableSortedListMap(logicalToPhysicalPins);
            physicalToLogicalPins = immutableSortedStringMap(physicalToLogicalPins);
            logicalPinSiteWires = immutableSortedStringMap(logicalPinSiteWires);
        }

        static CellFingerprint from(Cell cell) {
            return new CellFingerprint(
                cell.getName(),
                cell.getType(),
                cell.getSiteName(),
                cell.getBELName(),
                cellPinMappingsL2P(cell),
                cellPinMappingsP2L(cell),
                cellLogicalPinSiteWires(cell)
            );
        }
    }

    public record NetFingerprint(
        String name,
        String sourcePin,
        List<String> sinkPins,
        List<String> pips,
        List<String> allPins
    ) {
        public NetFingerprint {
            name = name == null ? "" : name;
            sourcePin = sourcePin == null ? "" : sourcePin;
            sinkPins = immutableSortedList(sinkPins);
            pips = immutableSortedList(pips);
            allPins = immutableSortedList(allPins);
        }

        static NetFingerprint from(Net net, Map<String, String> sitePinToLogicalPin) {
            SitePinInst source = net.getSource();
            List<SitePinInst> all = net.getPins() == null ? List.of() : net.getPins();
            return new NetFingerprint(
                net.getName(),
                logicalOrPhysicalPin(source, sitePinToLogicalPin),
                pinNames(net.getSinkPins(), sitePinToLogicalPin),
                pipNames(net),
                pinNames(all, sitePinToLogicalPin)
            );
        }
    }
}
