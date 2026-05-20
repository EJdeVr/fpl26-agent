package com.fpl26.rw.sandbox;

import com.fpl26.rw.sandbox.SandboxPhysicalSnapshot.CellFingerprint;
import com.fpl26.rw.sandbox.SandboxPhysicalSnapshot.NetFingerprint;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;

/**
 * Stable before/after diff of sandbox physical snapshots. The diff is meant to
 * seed bounded local timing probes. It intentionally reports only objects that
 * changed in the RapidWright physical design; it does not attempt to infer
 * Vivado-only global router, clock-skew, uncertainty, or constraint effects.
 */
public final class SandboxPhysicalDiff {
    private final List<String> createdCellNames;
    private final List<String> deletedCellNames;
    private final List<String> movedCellNames;
    private final List<String> changedCellNames;
    private final List<String> createdNetNames;
    private final List<String> deletedNetNames;
    private final List<String> changedNetSourceNames;
    private final List<String> changedNetSinkNames;
    private final List<String> changedNetPipNames;
    private final List<String> routeOnlyNetNames;
    private final List<PinConnectivityChange> changedPinConnectivity;
    private final List<PinConnectivityChange> movedSinkPins;
    private final List<String> changedBoundaryControlNetNames;

    public SandboxPhysicalDiff(
        Collection<String> createdCellNames,
        Collection<String> deletedCellNames,
        Collection<String> movedCellNames,
        Collection<String> changedCellNames,
        Collection<String> createdNetNames,
        Collection<String> deletedNetNames,
        Collection<String> changedNetSourceNames,
        Collection<String> changedNetSinkNames,
        Collection<String> changedNetPipNames,
        Collection<String> routeOnlyNetNames,
        Collection<PinConnectivityChange> changedPinConnectivity,
        Collection<PinConnectivityChange> movedSinkPins,
        Collection<String> changedBoundaryControlNetNames
    ) {
        this.createdCellNames = sortedList(createdCellNames);
        this.deletedCellNames = sortedList(deletedCellNames);
        this.movedCellNames = sortedList(movedCellNames);
        this.changedCellNames = sortedList(changedCellNames);
        this.createdNetNames = sortedList(createdNetNames);
        this.deletedNetNames = sortedList(deletedNetNames);
        this.changedNetSourceNames = sortedList(changedNetSourceNames);
        this.changedNetSinkNames = sortedList(changedNetSinkNames);
        this.changedNetPipNames = sortedList(changedNetPipNames);
        this.routeOnlyNetNames = sortedList(routeOnlyNetNames);
        this.changedPinConnectivity = sortedChanges(changedPinConnectivity);
        this.movedSinkPins = sortedChanges(movedSinkPins);
        this.changedBoundaryControlNetNames = sortedList(changedBoundaryControlNetNames);
    }

    public static SandboxPhysicalDiff between(
        SandboxPhysicalSnapshot before,
        SandboxPhysicalSnapshot after
    ) {
        SandboxPhysicalSnapshot left = before == null
            ? new SandboxPhysicalSnapshot(Map.of(), Map.of(), Map.of())
            : before;
        SandboxPhysicalSnapshot right = after == null
            ? new SandboxPhysicalSnapshot(Map.of(), Map.of(), Map.of())
            : after;

        Set<String> beforeCells = left.cells().keySet();
        Set<String> afterCells = right.cells().keySet();
        Set<String> createdCells = difference(afterCells, beforeCells);
        Set<String> deletedCells = difference(beforeCells, afterCells);
        Set<String> movedCells = new LinkedHashSet<>();
        Set<String> changedCells = new LinkedHashSet<>();
        for (String cellName : intersection(beforeCells, afterCells)) {
            CellFingerprint beforeCell = left.cells().get(cellName);
            CellFingerprint afterCell = right.cells().get(cellName);
            if (!stringEquals(beforeCell.siteName(), afterCell.siteName())
                || !stringEquals(beforeCell.belName(), afterCell.belName())) {
                movedCells.add(cellName);
            }
            if (!beforeCell.equals(afterCell)) {
                changedCells.add(cellName);
            }
        }

        Set<String> beforeNets = left.nets().keySet();
        Set<String> afterNets = right.nets().keySet();
        Set<String> createdNets = difference(afterNets, beforeNets);
        Set<String> deletedNets = difference(beforeNets, afterNets);
        Set<String> changedSources = new LinkedHashSet<>();
        Set<String> changedSinks = new LinkedHashSet<>();
        Set<String> changedPips = new LinkedHashSet<>();
        Set<String> routeOnly = new LinkedHashSet<>();
        for (String netName : intersection(beforeNets, afterNets)) {
            NetFingerprint beforeNet = left.nets().get(netName);
            NetFingerprint afterNet = right.nets().get(netName);
            boolean sourceChanged = !stringEquals(beforeNet.sourcePin(), afterNet.sourcePin());
            boolean sinksChanged = !beforeNet.sinkPins().equals(afterNet.sinkPins());
            boolean pipsChanged = !beforeNet.pips().equals(afterNet.pips());
            if (sourceChanged) {
                changedSources.add(netName);
            }
            if (sinksChanged) {
                changedSinks.add(netName);
            }
            if (pipsChanged) {
                changedPips.add(netName);
            }
            if (pipsChanged && !sourceChanged && !sinksChanged) {
                routeOnly.add(netName);
            }
        }

        List<PinConnectivityChange> pinChanges = pinConnectivityChanges(left, right);
        List<PinConnectivityChange> movedSinks = movedSinkPins(pinChanges);
        Set<String> changedControlNets = changedBoundaryControlNets(
            left,
            right,
            createdNets,
            deletedNets,
            changedSources,
            changedSinks,
            changedPips,
            pinChanges
        );

        return new SandboxPhysicalDiff(
            createdCells,
            deletedCells,
            movedCells,
            changedCells,
            createdNets,
            deletedNets,
            changedSources,
            changedSinks,
            changedPips,
            routeOnly,
            pinChanges,
            movedSinks,
            changedControlNets
        );
    }

    public List<String> createdCellNames() {
        return createdCellNames;
    }

    public List<String> deletedCellNames() {
        return deletedCellNames;
    }

    public List<String> movedCellNames() {
        return movedCellNames;
    }

    public List<String> changedCellNames() {
        return changedCellNames;
    }

    public List<String> createdNetNames() {
        return createdNetNames;
    }

    public List<String> deletedNetNames() {
        return deletedNetNames;
    }

    public List<String> changedNetSourceNames() {
        return changedNetSourceNames;
    }

    public List<String> changedNetSinkNames() {
        return changedNetSinkNames;
    }

    public List<String> changedNetPipNames() {
        return changedNetPipNames;
    }

    public List<String> routeOnlyNetNames() {
        return routeOnlyNetNames;
    }

    public List<PinConnectivityChange> changedPinConnectivity() {
        return changedPinConnectivity;
    }

    public List<PinConnectivityChange> movedSinkPins() {
        return movedSinkPins;
    }

    public List<String> changedBoundaryControlNetNames() {
        return changedBoundaryControlNetNames;
    }

    public boolean hasChanges() {
        return !createdCellNames.isEmpty()
            || !deletedCellNames.isEmpty()
            || !changedCellNames.isEmpty()
            || !createdNetNames.isEmpty()
            || !deletedNetNames.isEmpty()
            || !changedNetSourceNames.isEmpty()
            || !changedNetSinkNames.isEmpty()
            || !changedNetPipNames.isEmpty()
            || !changedPinConnectivity.isEmpty();
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("created_cell_count", createdCellNames.size());
        values.put("deleted_cell_count", deletedCellNames.size());
        values.put("moved_cell_count", movedCellNames.size());
        values.put("changed_cell_count", changedCellNames.size());
        values.put("created_net_count", createdNetNames.size());
        values.put("deleted_net_count", deletedNetNames.size());
        values.put("changed_net_source_count", changedNetSourceNames.size());
        values.put("changed_net_sink_count", changedNetSinkNames.size());
        values.put("changed_net_pip_count", changedNetPipNames.size());
        values.put("route_only_net_count", routeOnlyNetNames.size());
        values.put("changed_pin_connectivity_count", changedPinConnectivity.size());
        values.put("moved_sink_pin_count", movedSinkPins.size());
        values.put("changed_boundary_control_net_count", changedBoundaryControlNetNames.size());
        values.put("created_cell_names", createdCellNames);
        values.put("deleted_cell_names", deletedCellNames);
        values.put("moved_cell_names", movedCellNames);
        values.put("changed_cell_names", changedCellNames);
        values.put("created_net_names", createdNetNames);
        values.put("deleted_net_names", deletedNetNames);
        values.put("changed_net_source_names", changedNetSourceNames);
        values.put("changed_net_sink_names", changedNetSinkNames);
        values.put("changed_net_pip_names", changedNetPipNames);
        values.put("route_only_net_names", routeOnlyNetNames);
        values.put("changed_pin_connectivity", changeMaps(changedPinConnectivity));
        values.put("moved_sink_pins", changeMaps(movedSinkPins));
        values.put("changed_boundary_control_net_names", changedBoundaryControlNetNames);
        return values;
    }

    private static List<PinConnectivityChange> pinConnectivityChanges(
        SandboxPhysicalSnapshot before,
        SandboxPhysicalSnapshot after
    ) {
        Set<String> pins = new TreeSet<>();
        pins.addAll(before.logicalPinToNet().keySet());
        pins.addAll(after.logicalPinToNet().keySet());
        List<PinConnectivityChange> changes = new ArrayList<>();
        for (String pin : pins) {
            String beforeNet = before.logicalPinToNet().getOrDefault(pin, "");
            String afterNet = after.logicalPinToNet().getOrDefault(pin, "");
            if (!stringEquals(beforeNet, afterNet)) {
                changes.add(new PinConnectivityChange(pin, beforeNet, afterNet));
            }
        }
        return sortedChanges(changes);
    }

    private static List<PinConnectivityChange> movedSinkPins(
        Collection<PinConnectivityChange> changes
    ) {
        List<PinConnectivityChange> moved = new ArrayList<>();
        if (changes != null) {
            for (PinConnectivityChange change : changes) {
                if (change != null && !change.beforeNetName().isEmpty() && !change.afterNetName().isEmpty()) {
                    moved.add(change);
                }
            }
        }
        return sortedChanges(moved);
    }

    private static Set<String> changedBoundaryControlNets(
        SandboxPhysicalSnapshot before,
        SandboxPhysicalSnapshot after,
        Collection<String> createdNets,
        Collection<String> deletedNets,
        Collection<String> changedSources,
        Collection<String> changedSinks,
        Collection<String> changedPips,
        Collection<PinConnectivityChange> pinChanges
    ) {
        Set<String> candidates = new TreeSet<>();
        addAll(candidates, createdNets);
        addAll(candidates, deletedNets);
        addAll(candidates, changedSources);
        addAll(candidates, changedSinks);
        addAll(candidates, changedPips);
        for (PinConnectivityChange change : pinChanges) {
            if (change == null) {
                continue;
            }
            if (!change.beforeNetName().isEmpty()) {
                candidates.add(change.beforeNetName());
            }
            if (!change.afterNetName().isEmpty()) {
                candidates.add(change.afterNetName());
            }
        }
        Set<String> control = new TreeSet<>();
        for (String netName : candidates) {
            NetFingerprint beforeNet = before.nets().get(netName);
            NetFingerprint afterNet = after.nets().get(netName);
            if (looksControlOrStatic(netName, beforeNet) || looksControlOrStatic(netName, afterNet)) {
                control.add(netName);
            }
        }
        return control;
    }

    private static boolean looksControlOrStatic(String netName, NetFingerprint net) {
        String normalized = normalizeToken(netName);
        if (normalized.contains("clk")
            || normalized.contains("clock")
            || normalized.contains("rst")
            || normalized.contains("reset")
            || normalized.contains("clear")
            || normalized.contains("preset")
            || normalized.equals("ce")
            || normalized.contains("_ce")
            || normalized.contains("ce_")
            || normalized.contains("const")
            || normalized.contains("gnd")
            || normalized.contains("vcc")) {
            return true;
        }
        if (net == null) {
            return false;
        }
        for (String pin : net.allPins()) {
            if (looksControlPin(pin)) {
                return true;
            }
        }
        return false;
    }

    private static boolean looksControlPin(String pin) {
        String leaf = pin == null ? "" : pin.substring(pin.lastIndexOf('/') + 1).toUpperCase(Locale.ROOT);
        return leaf.equals("C")
            || leaf.equals("CLK")
            || leaf.equals("CE")
            || leaf.equals("R")
            || leaf.equals("S")
            || leaf.equals("SR")
            || leaf.equals("CLR")
            || leaf.equals("PRE")
            || leaf.equals("RESET");
    }

    private static String normalizeToken(String value) {
        return value == null ? "" : value.toLowerCase(Locale.ROOT);
    }

    private static List<Map<String, Object>> changeMaps(Collection<PinConnectivityChange> changes) {
        List<Map<String, Object>> rows = new ArrayList<>();
        if (changes != null) {
            for (PinConnectivityChange change : changes) {
                if (change != null) {
                    rows.add(change.toMap());
                }
            }
        }
        return rows;
    }

    private static Set<String> difference(Collection<String> left, Collection<String> right) {
        Set<String> result = new TreeSet<>();
        if (left != null) {
            result.addAll(left);
        }
        if (right != null) {
            result.removeAll(right);
        }
        return result;
    }

    private static Set<String> intersection(Collection<String> left, Collection<String> right) {
        Set<String> result = new TreeSet<>();
        if (left != null) {
            result.addAll(left);
        }
        if (right != null) {
            result.retainAll(new LinkedHashSet<>(right));
        } else {
            result.clear();
        }
        return result;
    }

    private static void addAll(Set<String> target, Collection<String> values) {
        if (target == null || values == null) {
            return;
        }
        for (String value : values) {
            if (value != null && !value.isEmpty()) {
                target.add(value);
            }
        }
    }

    private static boolean stringEquals(String left, String right) {
        return (left == null ? "" : left).equals(right == null ? "" : right);
    }

    private static List<String> sortedList(Collection<String> values) {
        Set<String> sorted = new TreeSet<>();
        if (values != null) {
            for (String value : values) {
                if (value != null && !value.isEmpty()) {
                    sorted.add(value);
                }
            }
        }
        return List.copyOf(sorted);
    }

    private static List<PinConnectivityChange> sortedChanges(
        Collection<PinConnectivityChange> changes
    ) {
        Map<String, PinConnectivityChange> sorted = new TreeMap<>();
        if (changes != null) {
            for (PinConnectivityChange change : changes) {
                if (change != null && !change.pinName().isEmpty()) {
                    sorted.put(
                        change.pinName()
                            + "\u0000"
                            + change.beforeNetName()
                            + "\u0000"
                            + change.afterNetName(),
                        change
                    );
                }
            }
        }
        return Collections.unmodifiableList(new ArrayList<>(sorted.values()));
    }

    public record PinConnectivityChange(
        String pinName,
        String beforeNetName,
        String afterNetName
    ) {
        public PinConnectivityChange {
            pinName = pinName == null ? "" : pinName;
            beforeNetName = beforeNetName == null ? "" : beforeNetName;
            afterNetName = afterNetName == null ? "" : afterNetName;
        }

        public Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("pin", pinName);
            values.put("before_net", beforeNetName);
            values.put("after_net", afterNetName);
            return values;
        }
    }
}
