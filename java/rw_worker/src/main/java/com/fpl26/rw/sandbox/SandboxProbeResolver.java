package com.fpl26.rw.sandbox;

import com.fpl26.rw.sandbox.SandboxPhysicalSnapshot.CellFingerprint;
import com.fpl26.rw.sandbox.SandboxPhysicalSnapshot.NetFingerprint;
import com.xilinx.rapidwright.design.Design;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Resolves canonical probe specs against one concrete physical design state.
 * Resolution produces evidence only; it does not rank or score candidates.
 */
public final class SandboxProbeResolver {
    public static final String STATUS_RESOLVED = "resolved";
    public static final String STATUS_ABSENT_IN_NOOP_EDIT_ONLY = "absent_in_noop_edit_only";
    public static final String STATUS_ABSENT_IN_EDIT_DELETED = "absent_in_edit_deleted";
    public static final String STATUS_UNRESOLVED = "unresolved";

    private SandboxProbeResolver() {
    }

    public static Resolution resolve(
        Design design,
        SandboxProbeSpec probe,
        SandboxEditIdentityMap identityMap,
        boolean originalNoop
    ) {
        return resolve(
            SandboxPhysicalSnapshot.fromDesign(design),
            probe,
            identityMap,
            originalNoop
        );
    }

    public static Resolution resolve(
        SandboxPhysicalSnapshot snapshot,
        SandboxProbeSpec probe,
        SandboxEditIdentityMap identityMap,
        boolean originalNoop
    ) {
        SandboxPhysicalSnapshot state = snapshot == null
            ? new SandboxPhysicalSnapshot(Map.of(), Map.of(), Map.of())
            : snapshot;
        SandboxEditIdentityMap identities = identityMap == null
            ? SandboxEditIdentityMap.empty()
            : identityMap;
        if (probe == null) {
            return unresolved("", "", "", "", "", "", "", "", List.of(), "missing probe");
        }
        if (originalNoop && probe.editOnly()) {
            return new Resolution(
                probe.stableKey(),
                probe.kind(),
                STATUS_ABSENT_IN_NOOP_EDIT_ONLY,
                "",
                "",
                "",
                "",
                "",
                "",
                List.of(),
                "edit-only probe is absent from no-op design"
            );
        }

        String resolvedSeedPin = resolvePin(probe.seedPin(), identities, originalNoop);
        String resolvedSinkPin = resolvePin(probe.sinkPin(), identities, originalNoop);
        String resolvedEndpointPin = resolvePin(probe.endpointPin(), identities, originalNoop);
        String resolvedSourcePin = resolvePin(probe.sourcePin(), identities, originalNoop);
        String resolvedCellName = identities.resolveCellName(probe.cellName(), originalNoop);
        String resolvedNetName = resolvedNetName(state, probe, identities, originalNoop, resolvedSeedPin, resolvedSinkPin);
        List<String> resolvedPathPins = resolvedPathPins(probe.pathPins(), identities, originalNoop);

        if (!probe.netName().isEmpty() && !resolvedNetName.isEmpty() && !state.nets().containsKey(resolvedNetName)) {
            return missingInEditedOrUnresolved(
                probe,
                originalNoop,
                resolvedSourcePin,
                resolvedSinkPin,
                resolvedSeedPin,
                resolvedEndpointPin,
                resolvedNetName,
                resolvedCellName,
                resolvedPathPins,
                "resolved net is absent: " + resolvedNetName
            );
        }
        if (!resolvedCellName.isEmpty() && !state.cells().containsKey(resolvedCellName)) {
            return missingInEditedOrUnresolved(
                probe,
                originalNoop,
                resolvedSourcePin,
                resolvedSinkPin,
                resolvedSeedPin,
                resolvedEndpointPin,
                resolvedNetName,
                resolvedCellName,
                resolvedPathPins,
                "resolved cell is absent: " + resolvedCellName
            );
        }
        String missingPin = firstMissingPathPin(state, resolvedPathPins);
        if (!missingPin.isEmpty()) {
            return missingInEditedOrUnresolved(
                probe,
                originalNoop,
                resolvedSourcePin,
                resolvedSinkPin,
                resolvedSeedPin,
                resolvedEndpointPin,
                resolvedNetName,
                resolvedCellName,
                resolvedPathPins,
                "resolved path pin is absent: " + missingPin
            );
        }
        if (!resolvedSeedPin.isEmpty() && !logicalPinExists(state, resolvedSeedPin)) {
            return missingInEditedOrUnresolved(
                probe,
                originalNoop,
                resolvedSourcePin,
                resolvedSinkPin,
                resolvedSeedPin,
                resolvedEndpointPin,
                resolvedNetName,
                resolvedCellName,
                resolvedPathPins,
                "resolved seed pin is absent: " + resolvedSeedPin
            );
        }
        if (!resolvedEndpointPin.isEmpty() && !logicalPinExists(state, resolvedEndpointPin)) {
            return missingInEditedOrUnresolved(
                probe,
                originalNoop,
                resolvedSourcePin,
                resolvedSinkPin,
                resolvedSeedPin,
                resolvedEndpointPin,
                resolvedNetName,
                resolvedCellName,
                resolvedPathPins,
                "resolved endpoint pin is absent: " + resolvedEndpointPin
            );
        }

        if (resolvedSourcePin.isEmpty() && !resolvedNetName.isEmpty()) {
            NetFingerprint net = state.nets().get(resolvedNetName);
            if (net != null) {
                resolvedSourcePin = net.sourcePin();
            }
        }
        if (resolvedSinkPin.isEmpty() && !resolvedSeedPin.isEmpty()) {
            resolvedSinkPin = resolvedSeedPin;
        }

        if (
            resolvedNetName.isEmpty()
                && resolvedSourcePin.isEmpty()
                && resolvedSinkPin.isEmpty()
                && resolvedSeedPin.isEmpty()
                && resolvedEndpointPin.isEmpty()
                && resolvedCellName.isEmpty()
                && resolvedPathPins.isEmpty()
        ) {
            return unresolved(
                probe.stableKey(),
                probe.kind(),
                resolvedSourcePin,
                resolvedSinkPin,
                resolvedSeedPin,
                resolvedEndpointPin,
                resolvedNetName,
                resolvedCellName,
                resolvedPathPins,
                "probe has no resolvable object fields"
            );
        }

        return new Resolution(
            probe.stableKey(),
            probe.kind(),
            STATUS_RESOLVED,
            resolvedSourcePin,
            resolvedSinkPin,
            resolvedSeedPin,
            resolvedEndpointPin,
            resolvedNetName,
            resolvedCellName,
            resolvedPathPins,
            "ok"
        );
    }

    private static String resolvedNetName(
        SandboxPhysicalSnapshot state,
        SandboxProbeSpec probe,
        SandboxEditIdentityMap identities,
        boolean originalNoop,
        String resolvedSeedPin,
        String resolvedSinkPin
    ) {
        String movedNet = identities.resolveMovedSinkNet(
            resolvedSeedPin.isEmpty() ? resolvedSinkPin : resolvedSeedPin,
            originalNoop
        );
        if (!movedNet.isEmpty()) {
            return movedNet;
        }
        if (!probe.netName().isEmpty()) {
            return identities.resolveNetName(probe.netName(), originalNoop);
        }
        String seedNet = state.logicalPinToNet().getOrDefault(resolvedSeedPin, "");
        if (!seedNet.isEmpty()) {
            return seedNet;
        }
        return state.logicalPinToNet().getOrDefault(resolvedSinkPin, "");
    }

    private static List<String> resolvedPathPins(
        List<String> pathPins,
        SandboxEditIdentityMap identities,
        boolean originalNoop
    ) {
        if (pathPins == null || pathPins.isEmpty()) {
            return List.of();
        }
        List<String> pins = new ArrayList<>();
        for (String pin : pathPins) {
            String resolved = resolvePin(pin, identities, originalNoop);
            if (!resolved.isEmpty()) {
                pins.add(resolved);
            }
        }
        return List.copyOf(pins);
    }

    private static String resolvePin(
        String pin,
        SandboxEditIdentityMap identities,
        boolean originalNoop
    ) {
        String safe = safeString(pin);
        return safe.isEmpty() ? "" : identities.resolveLogicalPin(safe, originalNoop);
    }

    private static String firstMissingPathPin(
        SandboxPhysicalSnapshot state,
        List<String> pathPins
    ) {
        if (pathPins == null) {
            return "";
        }
        for (String pin : pathPins) {
            if (!logicalPinExists(state, pin)) {
                return pin;
            }
        }
        return "";
    }

    private static boolean logicalPinExists(SandboxPhysicalSnapshot state, String logicalPin) {
        String safe = safeString(logicalPin);
        if (safe.isEmpty()) {
            return false;
        }
        if (state.logicalPinToNet().containsKey(safe)) {
            return true;
        }
        int slash = safe.lastIndexOf('/');
        if (slash <= 0 || slash >= safe.length() - 1) {
            return false;
        }
        String cellName = safe.substring(0, slash);
        String pinName = safe.substring(slash + 1);
        CellFingerprint cell = state.cells().get(cellName);
        if (cell == null) {
            return false;
        }
        return cell.logicalToPhysicalPins().containsKey(pinName)
            || cell.physicalToLogicalPins().containsKey(pinName)
            || cell.physicalToLogicalPins().containsValue(pinName)
            || cell.logicalPinSiteWires().containsKey(pinName);
    }

    private static Resolution missingInEditedOrUnresolved(
        SandboxProbeSpec probe,
        boolean originalNoop,
        String resolvedSourcePin,
        String resolvedSinkPin,
        String resolvedSeedPin,
        String resolvedEndpointPin,
        String resolvedNetName,
        String resolvedCellName,
        List<String> resolvedPathPins,
        String reason
    ) {
        String status = originalNoop ? STATUS_UNRESOLVED : STATUS_ABSENT_IN_EDIT_DELETED;
        return new Resolution(
            probe.stableKey(),
            probe.kind(),
            status,
            resolvedSourcePin,
            resolvedSinkPin,
            resolvedSeedPin,
            resolvedEndpointPin,
            resolvedNetName,
            resolvedCellName,
            resolvedPathPins,
            reason
        );
    }

    private static Resolution unresolved(
        String stableKey,
        String kind,
        String resolvedSourcePin,
        String resolvedSinkPin,
        String resolvedSeedPin,
        String resolvedEndpointPin,
        String resolvedNetName,
        String resolvedCellName,
        List<String> resolvedPathPins,
        String reason
    ) {
        return new Resolution(
            stableKey,
            kind,
            STATUS_UNRESOLVED,
            resolvedSourcePin,
            resolvedSinkPin,
            resolvedSeedPin,
            resolvedEndpointPin,
            resolvedNetName,
            resolvedCellName,
            resolvedPathPins,
            reason
        );
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    public record Resolution(
        String probeStableKey,
        String probeKind,
        String status,
        String resolvedSourcePin,
        String resolvedSinkPin,
        String resolvedSeedPin,
        String resolvedEndpointPin,
        String resolvedNetName,
        String resolvedCellName,
        List<String> resolvedPathPins,
        String reason
    ) {
        public Resolution {
            probeStableKey = safeString(probeStableKey);
            probeKind = safeString(probeKind);
            status = safeString(status);
            resolvedSourcePin = safeString(resolvedSourcePin);
            resolvedSinkPin = safeString(resolvedSinkPin);
            resolvedSeedPin = safeString(resolvedSeedPin);
            resolvedEndpointPin = safeString(resolvedEndpointPin);
            resolvedNetName = safeString(resolvedNetName);
            resolvedCellName = safeString(resolvedCellName);
            resolvedPathPins = resolvedPathPins == null ? List.of() : List.copyOf(resolvedPathPins);
            reason = safeString(reason);
        }

        public boolean resolved() {
            return STATUS_RESOLVED.equals(status);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("probe_stable_key", probeStableKey);
            values.put("probe_kind", probeKind);
            values.put("status", status);
            values.put("resolved_source_pin", resolvedSourcePin);
            values.put("resolved_sink_pin", resolvedSinkPin);
            values.put("resolved_seed_pin", resolvedSeedPin);
            values.put("resolved_endpoint_pin", resolvedEndpointPin);
            values.put("resolved_net", resolvedNetName);
            values.put("resolved_cell", resolvedCellName);
            values.put("resolved_path_pins", resolvedPathPins);
            values.put("reason", reason);
            return values;
        }
    }
}
