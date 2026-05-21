package com.fpl26.rw.edit;

import com.fpl26.rw.edit.PlacementSearch.SitePoint;
import com.fpl26.rw.edit.ReplicationModels.PinNetEvidence;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.BELPin;
import com.xilinx.rapidwright.device.SitePIP;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.NetSafety.clockLike;
import static com.fpl26.rw.edit.NetSafety.controlLike;
import static com.fpl26.rw.edit.NetSafety.routeFixed;
import static com.fpl26.rw.edit.NetSafety.safeVivadoRepairNet;
import static com.fpl26.rw.edit.NetSafety.staticLike;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.SinkRecovery.physicalPinMapping;
import static com.fpl26.rw.edit.SinkRecovery.safeSiteCells;
import static com.fpl26.rw.edit.SinkRecovery.safeSitePinFromLogicalPin;
import static com.fpl26.rw.edit.SinkRecovery.safeSiteWireNameFromLogicalPin;
import static com.fpl26.rw.edit.SinkRecovery.safeSiteWireNameFromPhysicalPin;
import static com.fpl26.rw.edit.SinkRecovery.sameSiteWire;
import static com.fpl26.rw.edit.SinkRecovery.sitePinFromPhysicalMapping;
import static com.fpl26.rw.edit.RouteRepair.siteNamesFromPins;
import static com.fpl26.rw.edit.RouteRepair.sitePinEvidenceNames;
import static com.fpl26.rw.edit.RouteRepair.sitePinIdentity;

public final class BoundaryEvidence {
    private BoundaryEvidence() {
    }

    public static Map<String, Object> boundaryPin(
        String sourcePin,
        String replicaPin,
        String equivalentPin,
        String net
    ) {
        Map<String, Object> item = new LinkedHashMap<>();
        item.put("source_pin", sourcePin);
        if (replicaPin != null) {
            item.put("replica_pin", replicaPin);
        }
        if (equivalentPin != null) {
            item.put("equivalent_pin", equivalentPin);
        }
        item.put("net", net);
        return item;
    }

    public static BoundaryNetEvidence boundaryNetEvidence(
        Design design,
        Cell sourceCell,
        String pinName,
        PlacementTarget target,
        double span,
        PinNetEvidence pinEvidence,
        Net net
    ) {
        if (design == null || sourceCell == null || target == null || pinName == null) {
            return BoundaryNetEvidence.unavailable(pinName, "missing_source_or_target_context");
        }
        String netName = net == null ? pinEvidence.certificateNetName() : net.getName();
        if (net == null) {
            return BoundaryNetEvidence.unresolved(
                pinName,
                pinEvidence,
                netName,
                "boundary_net_not_resolved_in_design"
            );
        }
        SitePoint targetPoint = SitePoint.fromTarget(design, target);
        SitePoint sourcePoint = SitePoint.fromSitePin(net.getSource());
        double distance = targetPoint.hasValue() && sourcePoint.hasValue()
            ? sourcePoint.distanceTo(targetPoint)
            : 0.0;
        Cell driverCell = physicalDriverCellForNet(design, net);
        return BoundaryNetEvidence.fromNet(
            design,
            sourceCell,
            pinName,
            pinEvidence,
            net,
            target,
            distance,
            targetPoint.hasValue() && sourcePoint.hasValue()
                ? bounded(distance / Math.max(1.0, span))
                : 1.0,
            driverCell
        );
    }

    public static BoundaryNetEvidence boundaryNetEvidenceWithoutTarget(
        Design design,
        Cell sourceCell,
        String pinName,
        PinNetEvidence pinEvidence,
        Net net
    ) {
        if (design == null || sourceCell == null || pinName == null) {
            return BoundaryNetEvidence.unavailable(pinName, "missing_source_context");
        }
        if (pinEvidence == null) {
            return BoundaryNetEvidence.unavailable(pinName, "missing_pin_net_evidence");
        }
        String netName = net == null ? pinEvidence.certificateNetName() : net.getName();
        if (net == null) {
            return BoundaryNetEvidence.unresolved(
                pinName,
                pinEvidence,
                netName,
                "boundary_net_not_resolved_in_design"
            );
        }
        Cell driverCell = physicalDriverCellForNet(design, net);
        return BoundaryNetEvidence.fromNet(
            design,
            sourceCell,
            pinName,
            pinEvidence,
            net,
            null,
            0.0,
            1.0,
            driverCell
        );
    }

    public static Cell physicalDriverCellForNet(Design design, Net net) {
        if (design == null || net == null || net.getSource() == null || net.getSource().getSiteInst() == null) {
            return null;
        }
        SiteInst sourceSite = net.getSource().getSiteInst();
        for (Cell cell : safeSiteCells(sourceSite)) {
            if (cell == null || cell.getSiteInst() == null || !cell.getSiteInst().equals(sourceSite)) {
                continue;
            }
            for (String pinName : possibleOutputDriverLogicalPins(cell)) {
                if (!net.getName().equals(connectedNetNameStrict(design, cell.getName(), pinName))) {
                    continue;
                }
                SitePinInst pin = safeSitePinFromLogicalPin(cell, pinName);
                if (pin == null) {
                    pin = sitePinFromPhysicalMapping(cell, pinName);
                }
                if (pin == null || pin.isOutPin()) {
                    return cell;
                }
            }
        }
        return null;
    }

    public static List<Cell> logicalDriverCellsForNet(
        Design design,
        Net net,
        Cell sourceCell,
        BoundaryNetEvidence boundaryEvidence
    ) {
        if (design == null || net == null || net.getName() == null) {
            return List.of();
        }
        if (boundaryEvidence != null && !boundaryEvidence.physicalDriverCell.isEmpty()) {
            Cell physicalDriver = design.getCell(boundaryEvidence.physicalDriverCell);
            if (physicalDriver != null) {
                return List.of(physicalDriver);
            }
        }
        Set<SiteInst> sitesToInspect = new LinkedHashSet<>();
        if (sourceCell != null && sourceCell.getSiteInst() != null) {
            sitesToInspect.add(sourceCell.getSiteInst());
        }
        SitePinInst sourcePin = net.getSource();
        if (sourcePin != null && sourcePin.getSiteInst() != null) {
            sitesToInspect.add(sourcePin.getSiteInst());
        }
        if (sitesToInspect.isEmpty()) {
            return List.of();
        }
        List<Cell> drivers = new ArrayList<>();
        for (SiteInst siteInst : sitesToInspect) {
            Collection<Cell> siteCells;
            try {
                siteCells = siteInst.getCells();
            } catch (RuntimeException exc) {
                siteCells = List.of();
            }
            for (Cell candidate : siteCells) {
                if (candidate == null || candidate.getName() == null) {
                    continue;
                }
                for (String pinName : possibleOutputDriverLogicalPins(candidate)) {
                    String drivenNet = connectedNetNameStrict(design, candidate.getName(), pinName);
                    if (net.getName().equals(drivenNet) && !drivers.contains(candidate)) {
                        drivers.add(candidate);
                    }
                }
            }
        }
        return drivers;
    }

    public static List<String> possibleDriverLogicalPins(Cell cell) {
        List<String> pins = new ArrayList<>(List.of(
            "Q",
            "O",
            "O5",
            "O6",
            "CO[0]",
            "CO[1]",
            "CO[2]",
            "CO[3]",
            "CO[4]",
            "CO[5]",
            "CO[6]",
            "CO[7]",
            "DOADO[0]",
            "DOADO[1]",
            "DOBDO[0]",
            "DOBDO[1]"
        ));
        if (cell != null) {
            try {
                pins.addAll(cell.getPinMappingsP2L().values());
            } catch (RuntimeException ignored) {
                // Keep common driver pins.
            }
            try {
                pins.addAll(cell.getPinMappingsL2P().keySet());
            } catch (RuntimeException ignored) {
                // Keep common driver pins.
            }
        }
        return uniqueStrings(pins);
    }

    public static List<String> possibleOutputDriverLogicalPins(Cell cell) {
        List<String> pins = new ArrayList<>();
        for (String pinName : possibleDriverLogicalPins(cell)) {
            if (pinLooksLikeOutputDriver(pinName)) {
                pins.add(pinName);
            }
        }
        return uniqueStrings(pins);
    }

    public static boolean pinLooksLikeOutputDriver(String pinName) {
        if (pinName == null || pinName.isEmpty()) {
            return false;
        }
        String upper = pinName.toUpperCase(Locale.ROOT);
        return upper.equals("Q")
            || upper.equals("O")
            || upper.equals("O5")
            || upper.equals("O6")
            || upper.startsWith("CO[")
            || upper.startsWith("O[")
            || upper.startsWith("DOADO[")
            || upper.startsWith("DOBDO[");
    }

    public static List<Map<String, Object>> siteWireBelPinEvidence(
        SiteInst siteInst,
        String siteWireName
    ) {
        if (siteInst == null || siteWireName == null || siteWireName.isEmpty()) {
            return List.of();
        }
        BELPin[] pins;
        try {
            pins = siteInst.getSiteWirePins(siteWireName);
        } catch (RuntimeException exc) {
            pins = null;
        }
        if (pins == null || pins.length == 0) {
            try {
                pins = siteInst.getSite().getBELPins(siteWireName);
            } catch (RuntimeException exc) {
                pins = null;
            }
        }
        if (pins == null) {
            return List.of();
        }
        List<Map<String, Object>> evidence = new ArrayList<>();
        for (BELPin pin : pins) {
            evidence.add(belPinEvidence(siteInst, pin));
        }
        return evidence;
    }

    public static Map<String, Object> belPinEvidence(SiteInst siteInst, BELPin pin) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        BEL bel = pin == null ? null : pin.getBEL();
        Cell occupied = siteInst == null || bel == null ? null : siteInst.getCell(bel);
        evidence.put("bel", bel == null ? "" : bel.getName());
        evidence.put("bel_pin", pin == null ? "" : pin.getName());
        evidence.put("site_wire", pin == null ? "" : safeString(pin.getSiteWireName()));
        evidence.put("direction", pin == null || pin.getDir() == null ? "" : String.valueOf(pin.getDir()));
        evidence.put("is_input", pin != null && pin.isInput());
        evidence.put("is_output", pin != null && pin.isOutput());
        evidence.put("connected_site_pin", pin == null ? "" : safeString(pin.getConnectedSitePinName()));
        evidence.put("occupied_cell", occupied == null ? "" : occupied.getName());
        evidence.put("occupied_cell_type", occupied == null ? "" : occupied.getType());
        evidence.put("occupied_cell_bel", occupied == null ? "" : occupied.getBELName());
        return evidence;
    }

    public static List<Map<String, Object>> siteLocalPipEvidence(
        SiteInst siteInst,
        String siteWireName
    ) {
        if (siteInst == null || siteWireName == null || siteWireName.isEmpty()) {
            return List.of();
        }
        Collection<SitePIP> sitePips;
        try {
            sitePips = siteInst.getUsedSitePIPs();
        } catch (RuntimeException exc) {
            sitePips = List.of();
        }
        List<Map<String, Object>> evidence = new ArrayList<>();
        for (SitePIP sitePip : sitePips) {
            BELPin input = sitePip == null ? null : sitePip.getInputPin();
            BELPin output = sitePip == null ? null : sitePip.getOutputPin();
            boolean touchesWire = sameSiteWire(siteWireName, input == null ? null : input.getSiteWireName())
                || sameSiteWire(siteWireName, output == null ? null : output.getSiteWireName());
            if (!touchesWire) {
                continue;
            }
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("site_pip", sitePipName(siteInst, sitePip));
            item.put("bel", sitePip == null ? "" : sitePip.getBELName());
            item.put("input_pin", sitePip == null ? "" : sitePip.getInputPinName());
            item.put("output_pin", sitePip == null ? "" : sitePip.getOutputPinName());
            item.put("input_site_wire", input == null ? "" : safeString(input.getSiteWireName()));
            item.put("output_site_wire", output == null ? "" : safeString(output.getSiteWireName()));
            evidence.add(item);
        }
        return evidence;
    }

    private static String sitePipName(SiteInst siteInst, SitePIP sitePip) {
        if (sitePip == null || siteInst == null || siteInst.getSite() == null) {
            return "";
        }
        try {
            return sitePip.getName(siteInst.getSite());
        } catch (RuntimeException exc) {
            return sitePip.toString();
        }
    }

    private static boolean spansMultipleSites(List<SitePinInst> pins) {
        String siteName = null;
        for (SitePinInst pin : pins) {
            if (pin == null) {
                continue;
            }
            String current = pin.getSiteInstName();
            if (current == null || current.isEmpty()) {
                continue;
            }
            if (siteName == null) {
                siteName = current;
            } else if (!siteName.equals(current)) {
                return true;
            }
        }
        return false;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private static double bounded(double value) {
        if (Double.isNaN(value) || Double.isInfinite(value)) {
            return 0.0;
        }
        return Math.max(0.0, Math.min(1.0, value));
    }

    private static double roundedScore(double value) {
        return Math.round(bounded(value) * 1000000.0) / 1000000.0;
    }

    private static List<String> sampleStrings(Collection<String> values, int maxItems) {
        List<String> sample = new ArrayList<>();
        for (String value : values) {
            if (value == null || value.isEmpty()) {
                continue;
            }
            sample.add(value);
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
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

    public static final class BoundaryNetCost {
        public final String netName;
        public final double cost;
        public final boolean hasPhysicalEvidence;
        public final int netCount;

        public BoundaryNetCost(
            String netName,
            double cost,
            boolean hasPhysicalEvidence,
            int netCount
        ) {
            this.netName = netName;
            this.cost = cost;
            this.hasPhysicalEvidence = hasPhysicalEvidence;
            this.netCount = netCount;
        }
    }

    public static final class BoundaryNetEvidence {
        public final String pinName;
        public final String netName;
        public final String physicalNetName;
        public final String logicalNetName;
        public final boolean resolvedNet;
        public final boolean staticNet;
        public final boolean staticLikeNet;
        public final boolean clockNet;
        public final boolean clockLikeNet;
        public final boolean controlLikeNet;
        public final boolean fixedRoute;
        public final boolean safeVivadoRepair;
        public final boolean hasPhysicalSource;
        public final boolean hasPhysicalSinks;
        public final boolean hasPips;
        public final int pipCount;
        public final int physicalSinkCount;
        public final String physicalSourcePin;
        public final String physicalSourceSite;
        public final List<String> samplePhysicalSinkPins;
        public final List<String> samplePhysicalSinkSites;
        public final String physicalDriverCell;
        public final String physicalDriverType;
        public final String physicalDriverSite;
        public final String physicalDriverBel;
        public final String sourcePhysicalPinMapping;
        public final String sourceLogicalSiteWire;
        public final String sourcePhysicalSiteWire;
        public final String targetSite;
        public final String targetBel;
        public final double distanceToTarget;
        public final double cost;
        public final boolean siteLocalOnly;
        public final boolean interSiteRouteEvidence;
        public final String classification;
        public final String failureReason;

        private BoundaryNetEvidence(
            String pinName,
            String netName,
            String physicalNetName,
            String logicalNetName,
            boolean resolvedNet,
            boolean staticNet,
            boolean staticLikeNet,
            boolean clockNet,
            boolean clockLikeNet,
            boolean controlLikeNet,
            boolean fixedRoute,
            boolean safeVivadoRepair,
            boolean hasPhysicalSource,
            boolean hasPhysicalSinks,
            boolean hasPips,
            int pipCount,
            int physicalSinkCount,
            String physicalSourcePin,
            String physicalSourceSite,
            List<String> samplePhysicalSinkPins,
            List<String> samplePhysicalSinkSites,
            String physicalDriverCell,
            String physicalDriverType,
            String physicalDriverSite,
            String physicalDriverBel,
            String sourcePhysicalPinMapping,
            String sourceLogicalSiteWire,
            String sourcePhysicalSiteWire,
            String targetSite,
            String targetBel,
            double distanceToTarget,
            double cost,
            boolean siteLocalOnly,
            boolean interSiteRouteEvidence,
            String classification,
            String failureReason
        ) {
            this.pinName = pinName;
            this.netName = netName;
            this.physicalNetName = physicalNetName;
            this.logicalNetName = logicalNetName;
            this.resolvedNet = resolvedNet;
            this.staticNet = staticNet;
            this.staticLikeNet = staticLikeNet;
            this.clockNet = clockNet;
            this.clockLikeNet = clockLikeNet;
            this.controlLikeNet = controlLikeNet;
            this.fixedRoute = fixedRoute;
            this.safeVivadoRepair = safeVivadoRepair;
            this.hasPhysicalSource = hasPhysicalSource;
            this.hasPhysicalSinks = hasPhysicalSinks;
            this.hasPips = hasPips;
            this.pipCount = pipCount;
            this.physicalSinkCount = physicalSinkCount;
            this.physicalSourcePin = physicalSourcePin;
            this.physicalSourceSite = physicalSourceSite;
            this.samplePhysicalSinkPins = List.copyOf(samplePhysicalSinkPins);
            this.samplePhysicalSinkSites = List.copyOf(samplePhysicalSinkSites);
            this.physicalDriverCell = physicalDriverCell;
            this.physicalDriverType = physicalDriverType;
            this.physicalDriverSite = physicalDriverSite;
            this.physicalDriverBel = physicalDriverBel;
            this.sourcePhysicalPinMapping = sourcePhysicalPinMapping;
            this.sourceLogicalSiteWire = sourceLogicalSiteWire;
            this.sourcePhysicalSiteWire = sourcePhysicalSiteWire;
            this.targetSite = targetSite;
            this.targetBel = targetBel;
            this.distanceToTarget = distanceToTarget;
            this.cost = cost;
            this.siteLocalOnly = siteLocalOnly;
            this.interSiteRouteEvidence = interSiteRouteEvidence;
            this.classification = classification;
            this.failureReason = failureReason;
        }

        public static BoundaryNetEvidence unavailable(String pinName, String reason) {
            return new BoundaryNetEvidence(
                pinName,
                "",
                "",
                "",
                false,
                false,
                false,
                false,
                false,
                false,
                false,
                false,
                false,
                false,
                false,
                0,
                0,
                "",
                "",
                List.of(),
                List.of(),
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                0.0,
                1.0,
                false,
                false,
                "boundary_evidence_unavailable",
                reason
            );
        }

        public static BoundaryNetEvidence unresolved(
            String pinName,
            PinNetEvidence pinEvidence,
            String netName,
            String reason
        ) {
            return new BoundaryNetEvidence(
                pinName,
                safeString(netName),
                safeString(pinEvidence.physicalNetName),
                safeString(pinEvidence.logicalNetName),
                false,
                false,
                staticLike(netName),
                false,
                clockLike(netName),
                controlLike(netName),
                false,
                false,
                false,
                false,
                false,
                0,
                0,
                "",
                "",
                List.of(),
                List.of(),
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                0.0,
                1.0,
                false,
                false,
                "unresolved_boundary_net",
                reason
            );
        }

        private static BoundaryNetEvidence fromNet(
            Design design,
            Cell sourceCell,
            String pinName,
            PinNetEvidence pinEvidence,
            Net net,
            PlacementTarget target,
            double distanceToTarget,
            double cost,
            Cell driverCell
        ) {
            List<SitePinInst> sinkPins = net.getSinkPins() == null
                ? List.of()
                : net.getSinkPins();
            int pipCount = 0;
            try {
                pipCount = net.getPIPs().size();
            } catch (RuntimeException ignored) {
                pipCount = 0;
            }
            SitePinInst source = net.getSource();
            List<SitePinInst> pinsForSpan = new ArrayList<>();
            if (source != null) {
                pinsForSpan.add(source);
            }
            pinsForSpan.addAll(sinkPins);
            boolean spansMultipleSites = spansMultipleSites(pinsForSpan);
            boolean hasPhysicalSource = source != null;
            boolean hasPhysicalSinks = !sinkPins.isEmpty();
            boolean hasPips = pipCount > 0;
            boolean siteLocalOnly = !hasPips && !spansMultipleSites;
            boolean interSiteRouteEvidence = hasPhysicalSource
                && hasPhysicalSinks
                && (hasPips || spansMultipleSites);
            String netName = net.getName();
            boolean staticNet = net.isStaticNet();
            boolean staticLikeNet = staticLike(netName);
            boolean clockNet = net.isClockNet();
            boolean clockLikeNet = clockLike(netName);
            boolean controlLikeNet = controlLike(netName);
            boolean fixedRoute = routeFixed(net);
            boolean safeRepair = safeVivadoRepairNet(net);
            String classification = boundaryClassification(
                pinName,
                staticNet,
                staticLikeNet,
                clockNet,
                clockLikeNet,
                controlLikeNet,
                fixedRoute,
                hasPhysicalSource,
                hasPhysicalSinks,
                hasPips,
                siteLocalOnly,
                interSiteRouteEvidence
            );
            String failureReason = boundaryFailureReason(
                pinName,
                classification,
                safeRepair,
                netName
            );
            String physicalPinMapping = physicalPinMapping(sourceCell, pinName);
            return new BoundaryNetEvidence(
                pinName,
                netName,
                safeString(pinEvidence.physicalNetName),
                safeString(pinEvidence.logicalNetName),
                true,
                staticNet,
                staticLikeNet,
                clockNet,
                clockLikeNet,
                controlLikeNet,
                fixedRoute,
                safeRepair,
                hasPhysicalSource,
                hasPhysicalSinks,
                hasPips,
                pipCount,
                sinkPins.size(),
                sitePinIdentity(source),
                source == null ? "" : source.getSiteInstName(),
                sampleStrings(sitePinEvidenceNames(sinkPins), 8),
                sampleStrings(siteNamesFromPins(sinkPins), 8),
                driverCell == null ? "" : driverCell.getName(),
                driverCell == null ? "" : driverCell.getType(),
                driverCell == null ? "" : driverCell.getSiteName(),
                driverCell == null ? "" : driverCell.getBELName(),
                safeString(physicalPinMapping),
                safeString(safeSiteWireNameFromLogicalPin(sourceCell, pinName)),
                safeString(safeSiteWireNameFromPhysicalPin(sourceCell, physicalPinMapping)),
                target == null ? "" : target.site,
                target == null ? "" : target.bel,
                distanceToTarget,
                cost,
                siteLocalOnly,
                interSiteRouteEvidence,
                classification,
                failureReason
            );
        }

        public BoundaryNetCost cost() {
            boolean hasEvidence = staticNet
                || staticLikeNet
                || (hasPhysicalSource && !physicalSourcePin.isEmpty());
            return new BoundaryNetCost(netName, cost, hasEvidence, netName.isEmpty() ? 0 : 1);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("pin", pinName);
            result.put("net", netName);
            result.put("physical_net", physicalNetName);
            result.put("logical_net", logicalNetName);
            result.put("classification", classification);
            result.put("failure_reason", failureReason);
            result.put("resolved_net", resolvedNet);
            result.put("static_net", staticNet);
            result.put("clock_net", clockNet);
            result.put("control_like_net", controlLikeNet);
            result.put("fixed_route", fixedRoute);
            result.put("safe_vivado_repair", safeVivadoRepair);
            result.put("has_physical_source", hasPhysicalSource);
            result.put("has_physical_sinks", hasPhysicalSinks);
            result.put("has_pips", hasPips);
            result.put("pip_count", pipCount);
            result.put("physical_sink_count", physicalSinkCount);
            result.put("physical_source_pin", physicalSourcePin);
            result.put("physical_source_site", physicalSourceSite);
            result.put("sample_physical_sink_pins", samplePhysicalSinkPins);
            result.put("sample_physical_sink_sites", samplePhysicalSinkSites);
            result.put("physical_driver_cell", physicalDriverCell);
            result.put("physical_driver_type", physicalDriverType);
            result.put("physical_driver_site", physicalDriverSite);
            result.put("physical_driver_bel", physicalDriverBel);
            result.put("source_physical_pin_mapping", sourcePhysicalPinMapping);
            result.put("source_logical_site_wire", sourceLogicalSiteWire);
            result.put("source_physical_site_wire", sourcePhysicalSiteWire);
            result.put("target_site", targetSite);
            result.put("target_bel", targetBel);
            result.put("distance_to_target", roundedScore(distanceToTarget));
            result.put("route_cost", roundedScore(cost));
            result.put("site_local_only", siteLocalOnly);
            result.put("inter_site_route_evidence", interSiteRouteEvidence);
            return result;
        }

        private static String boundaryClassification(
            String pinName,
            boolean staticNet,
            boolean staticLikeNet,
            boolean clockNet,
            boolean clockLikeNet,
            boolean controlLikeNet,
            boolean fixedRoute,
            boolean hasPhysicalSource,
            boolean hasPhysicalSinks,
            boolean hasPips,
            boolean siteLocalOnly,
            boolean interSiteRouteEvidence
        ) {
            if (staticNet || staticLikeNet) {
                return "static_boundary_net";
            }
            if (fixedRoute) {
                return "fixed_boundary_route";
            }
            if ("C".equals(pinName) && (clockNet || clockLikeNet)) {
                return "clock_boundary_net";
            }
            if ("D".equals(pinName) && (clockNet || clockLikeNet || controlLikeNet)) {
                return "unsafe_data_boundary_net";
            }
            if (!hasPhysicalSource && !hasPhysicalSinks && !hasPips) {
                return "site_local_or_unrouted_boundary";
            }
            if (hasPips && (!hasPhysicalSource || !hasPhysicalSinks)) {
                return "physical_route_without_source_sink_structure";
            }
            if (!hasPhysicalSource) {
                return "missing_physical_source";
            }
            if (!hasPhysicalSinks) {
                return "missing_physical_sinks";
            }
            if (siteLocalOnly) {
                return "site_local_boundary_net";
            }
            if (interSiteRouteEvidence) {
                return "ordinary_routed_inter_site_net";
            }
            return "boundary_route_evidence_incomplete";
        }

        private static String boundaryFailureReason(
            String pinName,
            String classification,
            boolean safeRepair,
            String netName
        ) {
            if ("D".equals(pinName)) {
                if (!safeRepair) {
                    return "data_boundary_unsafe_for_targeted_repair";
                }
                if (!List.of(
                    "ordinary_routed_inter_site_net"
                ).contains(classification)) {
                    return classification;
                }
            }
            if ("C".equals(pinName) && !"clock_boundary_net".equals(classification)) {
                return "clock_boundary_not_clock_like";
            }
            if (netName == null || netName.isEmpty()) {
                return "boundary_net_name_unavailable";
            }
            return "";
        }
    }
}
