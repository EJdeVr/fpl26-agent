package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.PinNetEvidence;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.SinkLogicalPinEvidence;
import com.fpl26.rw.edit.ReplicationModels.SinkRecoveryResult;
import com.fpl26.rw.edit.ReplicationModels.SinkSiteEvidence;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.edif.EDIFNet;
import com.xilinx.rapidwright.edif.EDIFPortInst;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class SinkRecovery {
    private static final List<String> COMMON_REPLICATION_SINK_LOGICAL_PINS = List.of(
        "D",
        "C",
        "CE",
        "R",
        "S",
        "CLR",
        "PRE",
        "SR",
        "SET",
        "RESET",
        "RST",
        "EN",
        "ENABLE",
        "I",
        "I0",
        "I1",
        "I2",
        "I3",
        "I4",
        "I5",
        "A",
        "A1",
        "A2",
        "B",
        "DI",
        "SRI"
    );

    private SinkRecovery() {
    }

    public static RecoveredSinkSet recoverSourceNetSinks(
        Design design,
        Net sourceNet,
        String sourceNetName
    ) {
        List<SitePinInst> sinkPins = sourceNet.getSinkPins();
        if (sinkPins == null || sinkPins.isEmpty()) {
            return RecoveredSinkSet.error("pre-mutation source net has no recoverable sinks");
        }
        List<String> logicalPins = new ArrayList<>();
        Map<String, String> physicalSitePins = new LinkedHashMap<>();
        Map<String, SinkSiteEvidence> sinkSiteEvidence = new LinkedHashMap<>();
        List<Map<String, Object>> groupedSinkProofs = new ArrayList<>();
        for (SitePinInst sinkPin : sinkPins) {
            if (sinkPin == null || sinkPin.getSiteInst() == null) {
                return RecoveredSinkSet.error(
                    "pre-mutation source net has a sink without site evidence"
                );
            }
            SinkRecoveryResult recovery = recoverLogicalSinkPinsAtSiteDetailed(
                design,
                sourceNetName,
                sinkPin
            );
            List<String> matches = recovery.logicalPins;
            if (matches.isEmpty()) {
                return RecoveredSinkSet.error(
                    "cannot recover logical sink identity for source-net site pin: "
                        + sinkPin.getName(),
                    recovery.ambiguityReport
                );
            }
            if (matches.size() > 1 && recovery.groupedSinkProof.isEmpty()) {
                return RecoveredSinkSet.error(
                    "ambiguous logical sink identity for source-net site pin: "
                        + sinkPin.getName()
                        + "; candidate_logical_pins="
                        + matches
                        + "; checked_evidence_sources="
                        + recovery.checkedEvidenceSources,
                    recovery.ambiguityReport
                );
            }
            if (!recovery.groupedSinkProof.isEmpty()) {
                groupedSinkProofs.add(recovery.groupedSinkProof);
            }
            for (String logicalPin : matches) {
                logicalPins.add(logicalPin);
                physicalSitePins.put(logicalPin, sinkPin.getName());
                sinkSiteEvidence.put(logicalPin, SinkSiteEvidence.fromSitePin(sinkPin));
            }
        }
        if (new LinkedHashSet<>(logicalPins).size() != logicalPins.size()) {
            return RecoveredSinkSet.error(
                "pre-mutation source net maps multiple physical sinks to one logical pin"
            );
        }
        return RecoveredSinkSet.ok(
            logicalPins,
            physicalSitePins,
            sinkSiteEvidence,
            groupedSinkProofs
        );
    }

    public static List<String> recoverLogicalSinkPinsAtSite(
        Design design,
        String sourceNetName,
        SitePinInst sinkPin
    ) {
        return recoverLogicalSinkPinsAtSiteDetailed(
            design,
            sourceNetName,
            sinkPin
        ).logicalPins;
    }

    public static SinkRecoveryResult recoverLogicalSinkPinsAtSiteDetailed(
        Design design,
        String sourceNetName,
        SitePinInst sinkPin
    ) {
        List<String> checkedEvidenceSources = List.of(
            "physical_site_pin",
            "site_wire",
            "bel_pin_site_wire_crosscheck",
            "edif_net_membership",
            "cell_logical_physical_pin_mapping",
            "corresponding_site_pin",
            "site_wire_net",
            "site_bel_occupancy"
        );
        List<String> matches = new ArrayList<>();
        List<String> exactSitePinMatches = new ArrayList<>();
        List<String> strictSiteWireMatches = new ArrayList<>();
        List<Map<String, Object>> candidateReports = new ArrayList<>();
        for (Cell cell : safeSiteCells(sinkPin.getSiteInst())) {
            if (cell == null
                || cell.getSiteInst() == null
                || !cell.getSiteInst().equals(sinkPin.getSiteInst())) {
                continue;
            }
            for (String pinName : replicationSinkLogicalPins(cell)) {
                SinkLogicalPinEvidence evidence = sinkLogicalPinEvidence(
                    design,
                    sourceNetName,
                    sinkPin,
                    cell,
                    pinName
                );
                if (!evidence.sourceNetMatches) {
                    continue;
                }
                candidateReports.add(evidence.toMap());
                if (!evidence.reachesSitePin) {
                    continue;
                }
                String logicalPin = cell.getName() + "/" + pinName;
                matches.add(logicalPin);
                if (evidence.exactSitePinProof) {
                    exactSitePinMatches.add(logicalPin);
                }
                if (evidence.strictSiteWireEdifProof) {
                    strictSiteWireMatches.add(logicalPin);
                }
            }
        }
        List<String> uniqueMatches = uniqueStrings(matches);
        List<String> uniqueExactSitePinMatches = uniqueStrings(exactSitePinMatches);
        List<String> uniqueStrictSiteWireMatches = uniqueStrings(strictSiteWireMatches);
        if (uniqueStrictSiteWireMatches.size() == 1) {
            return SinkRecoveryResult.ok(uniqueStrictSiteWireMatches, checkedEvidenceSources);
        }
        if (uniqueStrictSiteWireMatches.size() > 1) {
            Map<String, Object> groupedProof = groupedSinkProof(
                sourceNetName,
                sinkPin,
                uniqueStrictSiteWireMatches,
                candidateReports,
                checkedEvidenceSources
            );
            if (!groupedProof.isEmpty()) {
                return SinkRecoveryResult.okGrouped(
                    uniqueStrictSiteWireMatches,
                    checkedEvidenceSources,
                    groupedProof
                );
            }
        }
        if (
            uniqueMatches.size() > 1
                && uniqueExactSitePinMatches.size() == 1
                && uniqueStrictSiteWireMatches.isEmpty()
        ) {
            return SinkRecoveryResult.ok(uniqueExactSitePinMatches, checkedEvidenceSources);
        }
        Map<String, Object> ambiguity = new LinkedHashMap<>();
        if (uniqueMatches.isEmpty() || uniqueMatches.size() > 1) {
            ambiguity.put("physical_site_pin", sinkPin == null ? null : sinkPin.getName());
            ambiguity.put("site_inst", sinkPin == null ? null : sinkPin.getSiteInstName());
            ambiguity.put("site_wire", safeSiteWireName(sinkPin));
            ambiguity.put("source_net", sourceNetName);
            ambiguity.put("candidate_logical_pins", uniqueMatches);
            ambiguity.put("exact_site_pin_candidates", uniqueExactSitePinMatches);
            ambiguity.put("site_wire_edif_candidates", uniqueStrictSiteWireMatches);
            ambiguity.put("checked_evidence_sources", checkedEvidenceSources);
            ambiguity.put("candidate_pin_evidence", sampleMaps(candidateReports, 12));
            ambiguity.put(
                "ambiguity_reason",
                uniqueMatches.isEmpty()
                    ? "no_logical_pin_reaches_physical_site_pin"
                    : uniqueStrictSiteWireMatches.size() > 1
                        ? "multi_logical_sink_behind_site_pin_unresolved"
                        : "multiple_logical_pins_remain_possible"
            );
            if (uniqueStrictSiteWireMatches.size() > 1) {
                ambiguity.put(
                    "legacy_ambiguity_reason",
                    "ambiguous_sink_ownership_after_site_wire_bel_edif_crosscheck"
                );
            }
        }
        return new SinkRecoveryResult(uniqueMatches, checkedEvidenceSources, ambiguity, Map.of());
    }

    public static Map<String, Object> groupedSinkProof(
        String sourceNetName,
        SitePinInst sinkPin,
        List<String> groupedPins,
        List<Map<String, Object>> candidateReports,
        List<String> checkedEvidenceSources
    ) {
        if (groupedPins == null || groupedPins.size() < 2) {
            return Map.of();
        }
        List<Map<String, Object>> groupedReports = new ArrayList<>();
        Set<String> unresolved = new LinkedHashSet<>(groupedPins);
        for (Map<String, Object> report : candidateReports) {
            Object pin = report.get("logical_pin");
            if (!(pin instanceof String logicalPin) || !unresolved.contains(logicalPin)) {
                continue;
            }
            boolean strictSiteWire = Boolean.TRUE.equals(report.get("strict_site_wire_edif_proof"));
            boolean reachesSitePin = Boolean.TRUE.equals(report.get("reaches_site_pin"));
            boolean sourceNetMatches = Boolean.TRUE.equals(report.get("physical_net_matches"))
                || Boolean.TRUE.equals(report.get("logical_net_matches"));
            if (!strictSiteWire || !reachesSitePin || !sourceNetMatches) {
                return Map.of();
            }
            groupedReports.add(new LinkedHashMap<>(report));
            unresolved.remove(logicalPin);
        }
        if (!unresolved.isEmpty()) {
            return Map.of();
        }
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("proof_kind", "multi_logical_sink_behind_site_pin_grouped");
        proof.put("physical_site_pin", sinkPin == null ? null : sinkPin.getName());
        proof.put("site_inst", sinkPin == null ? null : sinkPin.getSiteInstName());
        proof.put("site_wire", safeSiteWireName(sinkPin));
        proof.put("source_net", sourceNetName);
        proof.put("grouped_logical_pins", groupedPins);
        proof.put("checked_evidence_sources", checkedEvidenceSources);
        proof.put("candidate_pin_evidence", sampleMaps(groupedReports, 12));
        proof.put(
            "acceptance_rule",
            "all surviving logical pins have strict site-wire plus source-net proof on the same physical site pin"
        );
        return proof;
    }

    public static SinkLogicalPinEvidence sinkLogicalPinEvidence(
        Design design,
        String sourceNetName,
        SitePinInst sinkPin,
        Cell cell,
        String logicalPinName
    ) {
        PinNetEvidence netEvidence = pinNetEvidence(design, cell.getName(), logicalPinName);
        String connectedNet = connectedNetNameStrict(design, cell.getName(), logicalPinName);
        boolean physicalNetMatches = sourceNetName != null && sourceNetName.equals(connectedNet);
        boolean logicalNetMatches = sourceNetName != null
            && sourceNetName.equals(netEvidence.logicalNetName);
        String physicalPinName = physicalPinMapping(cell, logicalPinName);
        String logicalSiteWire = safeSiteWireNameFromLogicalPin(cell, logicalPinName);
        String physicalSiteWire = safeSiteWireNameFromPhysicalPin(cell, physicalPinName);
        String sinkWireName = safeSiteWireName(sinkPin);
        SitePinInst logicalSitePin = safeSitePinFromLogicalPin(cell, logicalPinName);
        SitePinInst physicalSitePin = sitePinFromPhysicalMapping(cell, logicalPinName);
        List<String> correspondingSitePins = correspondingSitePinNames(cell, logicalPinName);
        boolean exactCorrespondingPin = sinkPin != null
            && correspondingSitePins.contains(sinkPin.getName());
        boolean exactLogicalSitePin = sameSitePin(logicalSitePin, sinkPin);
        boolean exactPhysicalSitePin = sameSitePin(physicalSitePin, sinkPin);
        boolean siteWireMatches = sameSiteWire(logicalSiteWire, sinkWireName)
            || sameSiteWire(physicalSiteWire, sinkWireName);
        boolean exactPhysicalPin = sinkPin != null
            && physicalPinName != null
            && physicalPinName.equals(sinkPin.getName())
            && siteWireMatches;
        boolean reachesSitePin = logicalPinReachesSitePin(cell, logicalPinName, sinkPin);
        boolean exactSitePinProof = exactCorrespondingPin
            || exactPhysicalPin
            || exactLogicalSitePin
            || exactPhysicalSitePin;
        boolean strictSiteWireEdifProof = (physicalNetMatches || logicalNetMatches)
            && siteWireMatches
            && (
                exactCorrespondingPin
                    || exactPhysicalPin
                    || exactLogicalSitePin
                    || exactPhysicalSitePin
            );
        return new SinkLogicalPinEvidence(
            cell.getName(),
            logicalPinName,
            cell.getType(),
            cell.getSiteName(),
            cell.getBELName(),
            physicalNetMatches || logicalNetMatches,
            physicalNetMatches,
            logicalNetMatches,
            reachesSitePin,
            exactSitePinProof,
            strictSiteWireEdifProof,
            siteWireMatches,
            connectedNet,
            netEvidence.logicalNetName,
            physicalPinName,
            logicalSiteWire,
            physicalSiteWire,
            sitePinIdentity(logicalSitePin),
            sitePinIdentity(physicalSitePin),
            correspondingSitePins
        );
    }

    public static List<String> correspondingSitePinNames(Cell cell, String logicalPinName) {
        List<String> names = new ArrayList<>();
        if (cell == null || logicalPinName == null) {
            return names;
        }
        try {
            names.addAll(cell.getAllCorrespondingSitePinNames(logicalPinName));
        } catch (RuntimeException ignored) {
            // Some RapidWright primitive mappings do not expose all corresponding pins.
        }
        try {
            String sitePin = cell.getCorrespondingSitePinName(logicalPinName);
            if (sitePin != null && !sitePin.isEmpty()) {
                names.add(sitePin);
            }
        } catch (RuntimeException ignored) {
            // Keep any all-corresponding evidence already recovered.
        }
        return uniqueStrings(names);
    }

    public static List<String> replicationSinkLogicalPins(Cell cell) {
        List<String> pins = new ArrayList<>(COMMON_REPLICATION_SINK_LOGICAL_PINS);
        try {
            pins.addAll(cell.getPinMappingsP2L().values());
        } catch (RuntimeException ignored) {
            // Keep the fixed common list when a primitive has no explicit map.
        }
        try {
            pins.addAll(cell.getPinMappingsL2P().keySet());
        } catch (RuntimeException ignored) {
            // Keep the fixed common list when a primitive has no explicit map.
        }
        return uniqueStrings(pins);
    }

    public static boolean logicalPinReachesSitePin(
        Cell cell,
        String logicalPinName,
        SitePinInst sinkPin
    ) {
        String sinkWireName = safeSiteWireName(sinkPin);
        if (sameSiteWire(safeSiteWireNameFromLogicalPin(cell, logicalPinName), sinkWireName)) {
            return true;
        }
        String physicalPinName;
        try {
            physicalPinName = cell.getPhysicalPinMapping(logicalPinName);
        } catch (RuntimeException ignored) {
            physicalPinName = null;
        }
        if (sameSiteWire(safeSiteWireNameFromPhysicalPin(cell, physicalPinName), sinkWireName)) {
            return true;
        }
        SitePinInst logicalSitePin = safeSitePinFromLogicalPin(cell, logicalPinName);
        if (logicalSitePin == null) {
            logicalSitePin = sitePinFromPhysicalMapping(cell, logicalPinName);
        }
        return sameSitePin(logicalSitePin, sinkPin);
    }

    public static SitePinInst safeSitePinFromLogicalPin(Cell cell, String logicalPinName) {
        try {
            return cell.getSitePinFromLogicalPin(logicalPinName, List.of());
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    public static SitePinInst sitePinFromPhysicalMapping(Cell cell, String logicalPinName) {
        if (cell.getSiteInst() == null) {
            return null;
        }
        String physicalPinName;
        try {
            physicalPinName = cell.getPhysicalPinMapping(logicalPinName);
        } catch (RuntimeException ignored) {
            physicalPinName = null;
        }
        if (physicalPinName != null) {
            String physicalSiteWire = safeSiteWireNameFromPhysicalPin(cell, physicalPinName);
            SitePinInst pin = cell.getSiteInst().getSitePinInst(physicalPinName);
            if (
                pin != null
                    && (
                        physicalSiteWire == null
                            || physicalSiteWire.isEmpty()
                            || sameSiteWire(safeSiteWireName(pin), physicalSiteWire)
                    )
            ) {
                return pin;
            }
            pin = sitePinFromSiteWireName(cell, physicalSiteWire);
            if (pin != null) {
                return pin;
            }
            pin = sitePinFromSiteWireNet(cell, physicalSiteWire);
            if (pin != null) {
                return pin;
            }
        }
        SitePinInst pin = sitePinFromSiteWireName(cell, safeSiteWireNameFromLogicalPin(cell, logicalPinName));
        if (pin != null) {
            return pin;
        }
        pin = sitePinFromSiteWireNet(cell, safeSiteWireNameFromLogicalPin(cell, logicalPinName));
        if (pin != null) {
            return pin;
        }
        try {
            for (String sitePinName : cell.getAllCorrespondingSitePinNames(logicalPinName)) {
                pin = cell.getSiteInst().getSitePinInst(sitePinName);
                if (pin != null) {
                    return pin;
                }
            }
        } catch (RuntimeException ignored) {
            return null;
        }
        return null;
    }

    public static String safeSiteWireNameFromPhysicalPin(Cell cell, String physicalPinName) {
        try {
            return cell.getSiteWireNameFromPhysicalPin(physicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    public static String safeSiteWireNameFromLogicalPin(Cell cell, String logicalPinName) {
        try {
            return cell.getSiteWireNameFromLogicalPin(logicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    public static String physicalPinMapping(Cell cell, String logicalPinName) {
        if (cell == null || logicalPinName == null || logicalPinName.isEmpty()) {
            return null;
        }
        try {
            return cell.getPhysicalPinMapping(logicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    public static Collection<Cell> safeSiteCells(SiteInst siteInst) {
        if (siteInst == null) {
            return List.of();
        }
        try {
            Collection<Cell> cells = siteInst.getCells();
            return cells == null ? List.of() : cells;
        } catch (RuntimeException exc) {
            return List.of();
        }
    }

    public static String safeSiteWireName(SitePinInst pin) {
        if (pin == null) {
            return null;
        }
        try {
            return pin.getSiteWireName();
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    public static boolean sameSiteWire(String left, String right) {
        return left != null && right != null && left.equals(right);
    }

    public static boolean sameSitePin(SitePinInst left, SitePinInst right) {
        if (left == null || right == null) {
            return false;
        }
        if (left.equals(right)) {
            return true;
        }
        return left.getSiteInst() != null
            && right.getSiteInst() != null
            && left.getSiteInst().equals(right.getSiteInst())
            && left.getName().equals(right.getName());
    }

    public static String connectedNetNameStrict(
        Design design,
        String cellName,
        String logicalPinName
    ) {
        Cell cell = design.getCell(cellName);
        if (cell == null || cell.getSiteInst() == null) {
            return null;
        }
        try {
            String siteWire = cell.getSiteWireNameFromLogicalPin(logicalPinName);
            if (siteWire == null || siteWire.isEmpty()) {
                return null;
            }
            Net net = cell.getSiteInst().getNetFromSiteWire(siteWire);
            if (net == null || net.getName() == null || net.getName().isEmpty()) {
                return null;
            }
            return net.getName();
        } catch (RuntimeException exc) {
            return null;
        }
    }

    public static PinNetEvidence pinNetEvidence(
        Design design,
        String cellName,
        String logicalPinName
    ) {
        String physicalNetName = connectedNetNameStrict(design, cellName, logicalPinName);
        EDIFNet logicalNet = null;
        String logicalNetName = null;
        Cell cell = design.getCell(cellName);
        if (cell != null && cell.getEDIFCellInst() != null) {
            try {
                EDIFPortInst portInst = cell.getEDIFCellInst().getPortInst(logicalPinName);
                if (portInst != null) {
                    logicalNet = portInst.getNet();
                    if (logicalNet == null) {
                        logicalNet = portInst.getInternalNet();
                    }
                    if (logicalNet != null) {
                        logicalNetName = logicalNet.getName();
                    }
                }
            } catch (RuntimeException ignored) {
                logicalNet = null;
                logicalNetName = null;
            }
        }
        return new PinNetEvidence(physicalNetName, logicalNet, logicalNetName);
    }

    public static String sitePinIdentity(SitePinInst pin) {
        if (pin == null) {
            return "";
        }
        String site = pin.getSiteInstName();
        String sitePin = pin.getSitePinName();
        if (site != null && !site.isEmpty() && sitePin != null && !sitePin.isEmpty()) {
            return site + "/" + sitePin;
        }
        String name = pin.getName();
        return name == null ? "" : name;
    }

    private static SitePinInst sitePinFromSiteWireName(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null) {
            return null;
        }
        return cell.getSiteInst().getSitePinInst(siteWireName);
    }

    private static SitePinInst sitePinFromSiteWireNet(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null) {
            return null;
        }
        Net net = cell.getSiteInst().getNetFromSiteWire(siteWireName);
        if (net == null) {
            return null;
        }
        SitePinInst match = null;
        for (SitePinInst candidate : cell.getSiteInst().getSitePinInsts()) {
            if (!net.equals(candidate.getNet())) {
                continue;
            }
            if (match != null && !match.equals(candidate)) {
                return null;
            }
            match = candidate;
        }
        return match;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private static List<Map<String, Object>> sampleMaps(
        Collection<Map<String, Object>> values,
        int maxItems
    ) {
        List<Map<String, Object>> sample = new ArrayList<>();
        for (Map<String, Object> value : values) {
            if (value == null || value.isEmpty()) {
                continue;
            }
            sample.add(new LinkedHashMap<>(value));
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
    }

    private static List<String> uniqueStrings(Collection<String> values) {
        List<String> unique = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || seen.contains(value)) {
                continue;
            }
            seen.add(value);
            unique.add(value);
        }
        return unique;
    }
}
