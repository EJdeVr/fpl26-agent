package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.LogicalPin;
import com.fpl26.rw.edit.ReplicationModels.PinNetEvidence;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.SinkSiteEvidence;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.edif.EDIFNet;
import com.xilinx.rapidwright.edif.EDIFPortInst;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class PostMutationEvidence {
    public final List<Map<String, Object>> originalSinks;
    public final List<Map<String, Object>> sinkPartition;
    public final Map<String, List<String>> sinkRepartition;
    public final List<Map<String, Object>> preservedBoundaryPins;
    public final String evidenceError;

    public PostMutationEvidence(
        List<Map<String, Object>> originalSinks,
        List<Map<String, Object>> sinkPartition,
        Map<String, List<String>> sinkRepartition,
        List<Map<String, Object>> preservedBoundaryPins,
        String evidenceError
    ) {
        this.originalSinks = originalSinks;
        this.sinkPartition = sinkPartition;
        this.sinkRepartition = sinkRepartition;
        this.preservedBoundaryPins = preservedBoundaryPins;
        this.evidenceError = evidenceError;
    }

    public static PostMutationEvidence postMutationEvidence(
        Design design,
        String replicationType,
        String sourceCellName,
        String sourceNetName,
        String driverPin,
        int selectedReplicaCount,
        String clusterPolicy,
        RecoveredSinkSet recoveredOriginalSinks,
        List<String> replicaCells,
        List<String> replicaNets,
        String primitiveType,
        Map<String, String> expectedFfProperties,
        List<String> boundaryPinNames,
        boolean verifyFfReplicaProof,
        String existingEvidenceError
    ) {
        String evidenceError = existingEvidenceError;
        List<Map<String, Object>> originalSinks = new ArrayList<>();
        Map<String, List<String>> pinsByDriver = new LinkedHashMap<>();
        pinsByDriver.put(driverPin, new ArrayList<>());
        Map<String, String> driverByNet = new LinkedHashMap<>();
        driverByNet.put(sourceNetName, driverPin);
        if (replicaCells.size() != selectedReplicaCount) {
            evidenceError = firstEvidenceError(
                evidenceError,
                "post_apply_replica_count_mismatch: expected "
                    + selectedReplicaCount
                    + " replica cells but found "
                    + replicaCells.size()
            );
        }
        for (int index = 0; index < replicaCells.size(); index++) {
            String replicaCellName = replicaCells.get(index);
            Cell replicaCell = design.getCell(replicaCellName);
            if (replicaCell == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_replica_count_mismatch: replica cell missing after mutation: "
                        + replicaCellName
                );
                continue;
            }
            if (primitiveType != null
                && !primitiveType.isEmpty()
                && !primitiveType.equals(replicaCell.getType())) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_replica_primitive_mismatch: replica primitive differs from source: "
                        + replicaCellName
                );
            }
            if (verifyFfReplicaProof && expectedFfProperties != null) {
                for (Map.Entry<String, String> expectedProperty : expectedFfProperties.entrySet()) {
                    String actualValue = ffSemanticPropertyValue(
                        replicaCell,
                        expectedProperty.getKey()
                    );
                    if (!expectedProperty.getValue().equals(actualValue)) {
                        evidenceError = firstEvidenceError(
                            evidenceError,
                            "post_apply_replica_property_mismatch: replica "
                                + expectedProperty.getKey()
                                + " differs from source: "
                                + replicaCellName
                        );
                    }
                }
            }
            String replicaDriverPin = replicaCellName + "/Q";
            pinsByDriver.put(replicaDriverPin, new ArrayList<>());
            if (index < replicaNets.size()) {
                driverByNet.put(replicaNets.get(index), replicaDriverPin);
            } else {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_replica_q_net_mismatch: missing replica Q net for "
                        + replicaCellName
                );
            }
            if (verifyFfReplicaProof) {
                String qNet = connectedNetNameStrict(design, replicaCellName, "Q");
                if (qNet == null || qNet.isEmpty()) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "post_apply_replica_q_net_mismatch: replica Q net is not proven for "
                            + replicaCellName
                    );
                } else if (index < replicaNets.size() && !qNet.equals(replicaNets.get(index))) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "post_apply_replica_q_net_mismatch: replica Q net does not match replica map for "
                            + replicaCellName
                    );
                }
            }
        }
        Set<String> assignedSinks = new LinkedHashSet<>();
        for (String logicalPin : recoveredOriginalSinks.logicalPins) {
            LogicalPin sinkPin = LogicalPin.from(logicalPin);
            if (sinkPin == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "cannot parse original sink logical pin: " + logicalPin
                );
                continue;
            }
            String connectedNet = connectedNetNameStrict(
                design,
                sinkPin.cellName,
                sinkPin.pinName
            );
            if (connectedNet == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "cannot resolve post-mutation sink connectivity for: " + logicalPin
                );
                continue;
            }
            String driver = driverByNet.get(connectedNet);
            if (driver == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_sink_partition_mismatch: original sink moved outside original/replica driver nets: "
                        + logicalPin
                );
                continue;
            }
            if (!assignedSinks.add(logicalPin)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_sink_partition_mismatch: duplicate original sink evidence after mutation: "
                        + logicalPin
                );
                continue;
            }
            pinsByDriver.get(driver).add(logicalPin);
            Map<String, Object> sink = new LinkedHashMap<>();
            sink.put("logical_pin", logicalPin);
            sink.put("physical_site_pin", recoveredOriginalSinks.physicalSitePins.get(logicalPin));
            sink.put("timing_path_indexes", List.of());
            originalSinks.add(sink);
        }
        Set<String> expectedSinks = new LinkedHashSet<>(recoveredOriginalSinks.logicalPins);
        if (!assignedSinks.equals(expectedSinks)) {
            evidenceError = firstEvidenceError(
                evidenceError,
                "post_apply_sink_partition_mismatch: post-mutation sink evidence does not cover every original sink exactly once"
            );
        }
        List<Map<String, Object>> sinkPartition = new ArrayList<>();
        Map<String, List<String>> sinkRepartition = new LinkedHashMap<>();
        for (Map.Entry<String, List<String>> entry : pinsByDriver.entrySet()) {
            if (entry.getValue().isEmpty()) {
                continue;
            }
            String currentDriver = entry.getKey();
            Map<String, Object> group = new LinkedHashMap<>();
            group.put("group_id", groupIdForDriver(driverPin, replicaCells, currentDriver));
            group.put("driver", currentDriver);
            group.put("sink_logical_pins", entry.getValue());
            group.put("centroid", centroidForPins(
                entry.getValue(),
                recoveredOriginalSinks.sinkSiteEvidence
            ));
            group.put("region", regionSummaryForPins(
                entry.getValue(),
                recoveredOriginalSinks.sinkSiteEvidence,
                clusterPolicy
            ));
            group.put("timing_summary", null);
            sinkPartition.add(group);
            sinkRepartition.put(currentDriver, entry.getValue());
        }
        List<Map<String, Object>> boundaryPins = new ArrayList<>();
        for (String replicaCell : replicaCells) {
            for (String pinName : uniqueStrings(boundaryPinNames)) {
                PinNetEvidence sourceNet = pinNetEvidence(design, sourceCellName, pinName);
                PinNetEvidence replicaNet = pinNetEvidence(design, replicaCell, pinName);
                if (!sourceNet.sameNet(replicaNet)) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "post_apply_boundary_net_mismatch: replica boundary pin is not proven on the source net: "
                            + replicaCell
                            + "/"
                            + pinName
                    );
                    continue;
                }
                Map<String, Object> item = new LinkedHashMap<>();
                item.put("source_pin", sourceCellName + "/" + pinName);
                item.put("replica_pin", replicaCell + "/" + pinName);
                item.put("net", sourceNet.certificateNetName());
                boundaryPins.add(item);
            }
        }
        if (boundaryPins.isEmpty()) {
            evidenceError = firstEvidenceError(
                evidenceError,
                "post_apply_boundary_net_mismatch: no preserved FF boundary-pin evidence after mutation"
            );
        }
        return new PostMutationEvidence(
            originalSinks,
            sinkPartition,
            sinkRepartition,
            boundaryPins,
            evidenceError
        );
    }

    public static PostMutationEvidence postMutationEvidenceForDrivers(
        Design design,
        RecoveredSinkSet recoveredOriginalSinks,
        Map<String, String> driverByGroup,
        String clusterPolicy,
        String existingEvidenceError
    ) {
        String evidenceError = existingEvidenceError;
        Map<String, List<String>> pinsByDriver = new LinkedHashMap<>();
        Map<String, String> driverByNet = new LinkedHashMap<>();
        for (Map.Entry<String, String> entry : driverByGroup.entrySet()) {
            String driverPin = entry.getValue();
            pinsByDriver.putIfAbsent(driverPin, new ArrayList<>());
            LogicalPin pin = LogicalPin.from(driverPin);
            if (pin == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "cannot parse driver pin after mutation: " + driverPin
                );
                continue;
            }
            String netName = connectedNetNameStrict(design, pin.cellName, pin.pinName);
            if (netName == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "cannot resolve driver net after mutation: " + driverPin
                );
                continue;
            }
            driverByNet.put(netName, driverPin);
        }
        List<Map<String, Object>> originalSinks = new ArrayList<>();
        Set<String> assignedSinks = new LinkedHashSet<>();
        for (String logicalPin : recoveredOriginalSinks.logicalPins) {
            LogicalPin sinkPin = LogicalPin.from(logicalPin);
            if (sinkPin == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "cannot parse original sink logical pin: " + logicalPin
                );
                continue;
            }
            String connectedNet = connectedNetNameStrict(design, sinkPin.cellName, sinkPin.pinName);
            String driver = connectedNet == null ? null : driverByNet.get(connectedNet);
            if (driver == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_sink_partition_mismatch: original sink moved outside original/replica driver nets: "
                        + logicalPin
                );
                continue;
            }
            if (!assignedSinks.add(logicalPin)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_sink_partition_mismatch: duplicate original sink evidence after mutation: "
                        + logicalPin
                );
                continue;
            }
            pinsByDriver.get(driver).add(logicalPin);
            Map<String, Object> sink = new LinkedHashMap<>();
            sink.put("logical_pin", logicalPin);
            sink.put("physical_site_pin", recoveredOriginalSinks.physicalSitePins.get(logicalPin));
            sink.put("timing_path_indexes", List.of());
            originalSinks.add(sink);
        }
        Set<String> expectedSinks = new LinkedHashSet<>(recoveredOriginalSinks.logicalPins);
        if (!assignedSinks.equals(expectedSinks)) {
            evidenceError = firstEvidenceError(
                evidenceError,
                "post_apply_sink_partition_mismatch: post-mutation sink evidence does not cover every original sink exactly once"
            );
        }
        List<Map<String, Object>> sinkPartition = new ArrayList<>();
        Map<String, List<String>> sinkRepartition = new LinkedHashMap<>();
        for (Map.Entry<String, List<String>> entry : pinsByDriver.entrySet()) {
            if (entry.getValue().isEmpty()) {
                continue;
            }
            Map<String, Object> group = new LinkedHashMap<>();
            group.put("group_id", groupIdForDriverMap(driverByGroup, entry.getKey()));
            group.put("driver", entry.getKey());
            group.put("sink_logical_pins", entry.getValue());
            group.put("centroid", centroidForPins(
                entry.getValue(),
                recoveredOriginalSinks.sinkSiteEvidence
            ));
            group.put("region", regionSummaryForPins(
                entry.getValue(),
                recoveredOriginalSinks.sinkSiteEvidence,
                clusterPolicy
            ));
            group.put("timing_summary", null);
            sinkPartition.add(group);
            sinkRepartition.put(entry.getKey(), entry.getValue());
        }
        return new PostMutationEvidence(
            originalSinks,
            sinkPartition,
            sinkRepartition,
            List.of(),
            evidenceError
        );
    }

    private static String groupIdForDriverMap(Map<String, String> driverByGroup, String driverPin) {
        for (Map.Entry<String, String> entry : driverByGroup.entrySet()) {
            if (entry.getValue().equals(driverPin)) {
                return entry.getKey();
            }
        }
        return "unknown";
    }

    private static String groupIdForDriver(
        String driverPin,
        List<String> replicaCells,
        String driver
    ) {
        if (driver.equals(driverPin)) {
            return "original";
        }
        for (int index = 0; index < replicaCells.size(); index++) {
            if (driver.equals(replicaCells.get(index) + "/Q")) {
                return "replica_" + index;
            }
        }
        return "unknown";
    }

    private static Map<String, Object> centroidForPins(
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        int count = 0;
        double xSum = 0.0;
        double ySum = 0.0;
        for (String pin : pins) {
            SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
            if (evidence == null || !evidence.hasCoordinates()) {
                continue;
            }
            xSum += evidence.siteX;
            ySum += evidence.siteY;
            count++;
        }
        if (count == 0) {
            return Map.of();
        }
        Map<String, Object> centroid = new LinkedHashMap<>();
        centroid.put("tile_x", xSum / count);
        centroid.put("tile_y", ySum / count);
        return centroid;
    }

    private static Map<String, Object> regionSummaryForPins(
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        String clusterPolicy
    ) {
        Set<String> regions = new LinkedHashSet<>();
        Set<String> sites = new LinkedHashSet<>();
        for (String pin : pins) {
            SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
            if (evidence == null) {
                continue;
            }
            if (evidence.clockRegion != null && !evidence.clockRegion.isEmpty()) {
                regions.add(evidence.clockRegion);
            }
            if (evidence.siteName != null && !evidence.siteName.isEmpty()) {
                sites.add(evidence.siteName);
            }
        }
        if (regions.isEmpty() && sites.isEmpty()) {
            return Map.of();
        }
        Map<String, Object> region = new LinkedHashMap<>();
        region.put(
            "clock_region",
            regions.size() == 1 ? regions.iterator().next() : "mixed:" + String.join(",", regions)
        );
        region.put("slr", null);
        return region;
    }

    private static String ffInitValue(Cell cell) {
        String init = cell == null ? null : cell.getPropertyValueString("INIT");
        if (init != null && !init.isEmpty()) {
            return init;
        }
        String primitiveType = cell == null ? null : cell.getType();
        if ("FDSE".equals(primitiveType) || "FDPE".equals(primitiveType)) {
            return "1'b1";
        }
        return "1'b0";
    }

    private static String ffSemanticPropertyValue(Cell cell, String propertyName) {
        if ("INIT".equals(propertyName)) {
            return ffInitValue(cell);
        }
        return cell == null ? null : cell.getPropertyValueString(propertyName);
    }

    public static String firstEvidenceError(String current, String next) {
        return current == null ? next : current;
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
            com.xilinx.rapidwright.design.Net net = cell.getSiteInst().getNetFromSiteWire(siteWire);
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

    private static List<String> uniqueStrings(Collection<String> values) {
        List<String> result = new ArrayList<>();
        if (values == null) {
            return result;
        }
        Set<String> seen = new LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || !seen.add(value)) {
                continue;
            }
            result.add(value);
        }
        return result;
    }
}
