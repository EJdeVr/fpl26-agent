package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.Tile;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

public final class CandidateGroupFeatureService {
    private static final String SCHEMA_VERSION = "rapidwright_mapping_report_v1";
    private static final String SOURCE = "RapidWright routed DCP";

    private final DcpStore store;

    public CandidateGroupFeatureService(DcpStore store) {
        this.store = store;
    }

    public String enrichCandidatePathGroups(String paramsJson) {
        String checkpointJson = JsonSupport.requiredObjectField(paramsJson, "checkpoint");
        Path checkpointPath = Path.of(
            JsonSupport.requiredStringField(checkpointJson, "path")
        ).toAbsolutePath().normalize();
        long expectedByteCount = JsonSupport.requiredStrictLongField(checkpointJson, "byte_count");
        String expectedSha256 = JsonSupport.requiredStringField(checkpointJson, "sha256");
        if (!JsonSupport.requiredBooleanField(paramsJson, "mapping_only")) {
            throw new IllegalArgumentException(
                "enrich_candidate_path_groups currently supports mapping_only=true only"
            );
        }
        String targetClock = JsonSupport.requiredStringField(paramsJson, "target_clock");
        int expectedGroupCount = JsonSupport.requiredStrictIntField(paramsJson, "candidate_group_count");
        String groupsArrayJson = JsonSupport.requiredArrayField(paramsJson, "candidate_groups");
        List<String> groupJsons = JsonSupport.objectArrayItems(groupsArrayJson);
        if (groupJsons.size() != expectedGroupCount) {
            throw new IllegalArgumentException(
                "candidate_group_count mismatch: expected "
                    + expectedGroupCount
                    + " objects, parsed "
                    + groupJsons.size()
            );
        }
        Design design = store.requireCurrentForIdentity(
            checkpointPath,
            expectedByteCount,
            expectedSha256
        );

        List<GroupMapping> groups = new ArrayList<>();
        Set<String> seenGroupIds = new HashSet<>();
        for (String groupJson : groupJsons) {
            GroupInput input = parseGroupInput(groupJson);
            if (!input.generatedGroupName.equals(input.candidateGroupId)) {
                throw new IllegalArgumentException(
                    "generated_vivado_path_group_name must equal candidate_group_id for "
                        + input.candidateGroupId
                );
            }
            if (!seenGroupIds.add(input.candidateGroupId)) {
                throw new IllegalArgumentException(
                    "Duplicate candidate_group_id: " + input.candidateGroupId
                );
            }
            groups.add(mapGroup(design, input));
        }

        Summary summary = summarize(groups);
        StringBuilder builder = new StringBuilder();
        appendStringField(builder, "schema_version", SCHEMA_VERSION);
        appendStringField(builder, "source", SOURCE);
        appendStringField(builder, "target_clock", targetClock);
        appendFieldName(builder, "checkpoint_identity");
        builder.append("{");
        appendStringField(builder, "path", checkpointPath.toString());
        appendLongField(builder, "byte_count", expectedByteCount);
        appendStringField(builder, "sha256", expectedSha256);
        builder.append("}");
        appendIntField(builder, "candidate_group_count", groups.size());
        appendFieldName(builder, "candidate_groups");
        builder.append("[");
        for (int index = 0; index < groups.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            appendGroup(builder, groups.get(index));
        }
        builder.append("]");
        appendFieldName(builder, "summary");
        builder.append("{");
        appendIntField(builder, "groups_with_unresolved_objects", summary.groupsWithUnresolvedObjects);
        appendIntField(builder, "total_unresolved_pins", summary.totalUnresolvedPins);
        appendIntField(builder, "total_unresolved_cells", summary.totalUnresolvedCells);
        appendIntField(builder, "total_unresolved_nets", summary.totalUnresolvedNets);
        builder.append("}");
        return builder.toString();
    }

    private static GroupInput parseGroupInput(String groupJson) {
        return new GroupInput(
            JsonSupport.requiredStringField(groupJson, "candidate_group_id"),
            JsonSupport.requiredStringField(groupJson, "generated_vivado_path_group_name"),
            JsonSupport.stringArrayField(groupJson, "ordered_pins"),
            JsonSupport.stringArrayField(groupJson, "ordered_cells"),
            JsonSupport.stringArrayField(groupJson, "ordered_nets"),
            JsonSupport.optionalIntField(groupJson, "representative_path_count", 0)
        );
    }

    private static GroupMapping mapGroup(Design design, GroupInput input) {
        GroupMapping result = new GroupMapping(input);
        for (String cellName : uniqueOrdered(input.orderedCells)) {
            Cell cell = design.getCell(cellName);
            if (cell == null) {
                result.unresolvedCells.add(new Unresolved(cellName, "cell_not_found"));
                continue;
            }
            result.resolvedCellNames.add(cellName);
            includeCellPlacement(result, cell);
        }

        List<Net> resolvedNets = new ArrayList<>();
        for (String netName : uniqueOrdered(input.orderedNets)) {
            Net net = design.getNet(netName);
            if (net == null) {
                result.unresolvedNets.add(new Unresolved(netName, "net_not_found"));
                continue;
            }
            result.resolvedNetNames.add(netName);
            resolvedNets.add(net);
            includeNetRoute(result, net);
        }

        for (String pinName : uniqueOrdered(input.orderedPins)) {
            PinResolution resolution = resolvePin(design, pinName);
            if (resolution.sitePin == null) {
                result.unresolvedPins.add(new Unresolved(pinName, resolution.reason));
                continue;
            }
            result.resolvedPinNames.add(pinName);
            includeSitePin(result, resolution.sitePin);
        }

        result.routeAvailability.netsWithPhysicalNet = resolvedNets.size();
        result.routeAvailability.netsMissingPhysicalNet = result.unresolvedNets.size();
        result.routeAvailability.netsWithPips = result.netsWithPips.size();
        result.routeAvailability.netsWithoutPips =
            resolvedNets.size() - result.routeAvailability.netsWithPips;
        result.routeAvailability.uniqueRouteTileCount = result.routeTileNames.size();
        result.routeAvailability.uniqueRoutePipCount = result.routePipKeys.size();
        return result;
    }

    private static PinResolution resolvePin(Design design, String pinName) {
        if (pinName == null || pinName.isBlank()) {
            return new PinResolution(null, "pin_name_empty");
        }
        int slashIndex = pinName.lastIndexOf('/');
        if (slashIndex <= 0 || slashIndex == pinName.length() - 1) {
            return new PinResolution(null, "top_level_or_pseudo_pin");
        }
        String cellName = pinName.substring(0, slashIndex);
        String logicalPinName = pinName.substring(slashIndex + 1);
        Cell cell = design.getCell(cellName);
        if (cell == null) {
            return new PinResolution(null, "cell_not_found_for_pin");
        }
        if (cell.getSiteInst() == null) {
            return new PinResolution(null, "cell_unplaced_for_pin");
        }
        SitePinInst pin = safeSitePinFromLogicalPin(cell, logicalPinName);
        if (pin != null) {
            return new PinResolution(pin, "");
        }
        pin = sitePinFromPhysicalMapping(cell, logicalPinName);
        if (pin != null) {
            return new PinResolution(pin, "");
        }
        return new PinResolution(null, "pin_mapping_not_found");
    }

    private static SitePinInst safeSitePinFromLogicalPin(Cell cell, String logicalPinName) {
        try {
            return cell.getSitePinFromLogicalPin(logicalPinName, Collections.emptyList());
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static SitePinInst sitePinFromPhysicalMapping(Cell cell, String logicalPinName) {
        SiteInst siteInst = cell.getSiteInst();
        if (siteInst == null) {
            return null;
        }
        String physicalPinName;
        try {
            physicalPinName = cell.getPhysicalPinMapping(logicalPinName);
        } catch (RuntimeException ignored) {
            physicalPinName = null;
        }
        if (physicalPinName != null && !physicalPinName.isBlank()) {
            SitePinInst pin = siteInst.getSitePinInst(physicalPinName);
            if (pin != null) {
                return pin;
            }
            pin = sitePinFromSiteWireName(cell, safeSiteWireNameFromPhysicalPin(cell, physicalPinName));
            if (pin != null) {
                return pin;
            }
            pin = sitePinFromSiteWireNet(cell, safeSiteWireNameFromPhysicalPin(cell, physicalPinName));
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
                pin = siteInst.getSitePinInst(sitePinName);
                if (pin != null) {
                    return pin;
                }
            }
        } catch (RuntimeException ignored) {
            return null;
        }
        return null;
    }

    private static SitePinInst sitePinFromSiteWireName(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null || siteWireName.isBlank()) {
            return null;
        }
        return cell.getSiteInst().getSitePinInst(siteWireName);
    }

    private static SitePinInst sitePinFromSiteWireNet(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null || siteWireName.isBlank()) {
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
            if (match != null) {
                return null;
            }
            match = candidate;
        }
        return match;
    }

    private static String safeSiteWireNameFromPhysicalPin(Cell cell, String physicalPinName) {
        try {
            return cell.getSiteWireNameFromPhysicalPin(physicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static String safeSiteWireNameFromLogicalPin(Cell cell, String logicalPinName) {
        try {
            return cell.getSiteWireNameFromLogicalPin(logicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static void includeCellPlacement(GroupMapping result, Cell cell) {
        Site site = cell.getSite();
        if (site != null && site.getName() != null && !site.getName().isBlank()) {
            result.siteNames.add(site.getName());
        }
        Tile tile = cell.getTile();
        if (tile != null && tile.getName() != null && !tile.getName().isBlank()) {
            result.tileNames.add(tile.getName());
        }
    }

    private static void includeSitePin(GroupMapping result, SitePinInst pin) {
        Site site = pin.getSite();
        if (site != null && site.getName() != null && !site.getName().isBlank()) {
            result.siteNames.add(site.getName());
        }
        Tile tile = pin.getTile();
        if (tile != null && tile.getName() != null && !tile.getName().isBlank()) {
            result.tileNames.add(tile.getName());
        }
    }

    private static void includeNetRoute(GroupMapping result, Net net) {
        List<PIP> pips = net.getPIPs();
        if (pips == null || pips.isEmpty()) {
            return;
        }
        result.netsWithPips.add(net.getName());
        for (PIP pip : pips) {
            result.routePipKeys.add(pipKey(pip));
            Tile tile = pip.getTile();
            if (tile != null && tile.getName() != null && !tile.getName().isBlank()) {
                result.routeTileNames.add(tile.getName());
                result.tileNames.add(tile.getName());
            }
        }
    }

    private static String pipKey(PIP pip) {
        Tile tile = pip.getTile();
        String tileName = tile == null ? "<no-tile>" : tile.getName();
        return tileName + ":" + pip.getStartWireIndex() + "->" + pip.getEndWireIndex();
    }

    private static Summary summarize(List<GroupMapping> groups) {
        Summary summary = new Summary();
        for (GroupMapping group : groups) {
            if (
                !group.unresolvedPins.isEmpty()
                    || !group.unresolvedCells.isEmpty()
                    || !group.unresolvedNets.isEmpty()
            ) {
                summary.groupsWithUnresolvedObjects++;
            }
            summary.totalUnresolvedPins += group.unresolvedPins.size();
            summary.totalUnresolvedCells += group.unresolvedCells.size();
            summary.totalUnresolvedNets += group.unresolvedNets.size();
        }
        return summary;
    }

    private static List<String> uniqueOrdered(List<String> values) {
        LinkedHashSet<String> unique = new LinkedHashSet<>();
        for (String value : values) {
            if (value != null && !value.isBlank()) {
                unique.add(value);
            }
        }
        return new ArrayList<>(unique);
    }

    private static void appendGroup(StringBuilder builder, GroupMapping group) {
        builder.append("{");
        appendStringField(builder, "candidate_group_id", group.input.candidateGroupId);
        appendStringField(
            builder,
            "generated_vivado_path_group_name",
            group.input.generatedGroupName
        );
        appendIntField(
            builder,
            "representative_path_count",
            group.input.representativePathCount
        );
        appendFieldName(builder, "input_object_counts");
        builder.append("{");
        appendIntField(builder, "pins", uniqueOrdered(group.input.orderedPins).size());
        appendIntField(builder, "cells", uniqueOrdered(group.input.orderedCells).size());
        appendIntField(builder, "nets", uniqueOrdered(group.input.orderedNets).size());
        builder.append("}");
        appendFieldName(builder, "resolved");
        builder.append("{");
        appendIntField(builder, "pins", group.resolvedPinNames.size());
        appendIntField(builder, "cells", group.resolvedCellNames.size());
        appendIntField(builder, "nets", group.resolvedNetNames.size());
        appendIntField(builder, "sites", group.siteNames.size());
        appendIntField(builder, "tiles", group.tileNames.size());
        appendIntField(builder, "routed_nets", group.netsWithPips.size());
        appendIntField(builder, "pips", group.routePipKeys.size());
        builder.append("}");
        appendFieldName(builder, "unresolved");
        builder.append("{");
        appendUnresolvedArray(builder, "pins", group.unresolvedPins);
        appendUnresolvedArray(builder, "cells", group.unresolvedCells);
        appendUnresolvedArray(builder, "nets", group.unresolvedNets);
        builder.append("}");
        appendFieldName(builder, "route_object_availability");
        builder.append("{");
        appendIntField(
            builder,
            "nets_with_physical_net",
            group.routeAvailability.netsWithPhysicalNet
        );
        appendIntField(
            builder,
            "nets_missing_physical_net",
            group.routeAvailability.netsMissingPhysicalNet
        );
        appendIntField(builder, "nets_with_pips", group.routeAvailability.netsWithPips);
        appendIntField(builder, "nets_without_pips", group.routeAvailability.netsWithoutPips);
        appendIntField(
            builder,
            "unique_route_tile_count",
            group.routeAvailability.uniqueRouteTileCount
        );
        appendIntField(
            builder,
            "unique_route_pip_count",
            group.routeAvailability.uniqueRoutePipCount
        );
        builder.append("}");
        builder.append("}");
    }

    private static void appendUnresolvedArray(
        StringBuilder builder,
        String fieldName,
        List<Unresolved> unresolved
    ) {
        appendFieldName(builder, fieldName);
        builder.append("[");
        for (int index = 0; index < unresolved.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            Unresolved item = unresolved.get(index);
            builder.append("{");
            appendStringField(builder, "name", item.name);
            appendStringField(builder, "reason", item.reason);
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendFieldName(StringBuilder builder, String name) {
        if (builder.length() > 0) {
            char previous = builder.charAt(builder.length() - 1);
            if (previous != '{' && previous != '[' && previous != ':') {
                builder.append(",");
            }
        }
        builder.append("\"").append(JsonSupport.escape(name)).append("\":");
    }

    private static void appendStringField(StringBuilder builder, String name, String value) {
        appendFieldName(builder, name);
        builder.append("\"").append(JsonSupport.escape(value)).append("\"");
    }

    private static void appendIntField(StringBuilder builder, String name, int value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static void appendLongField(StringBuilder builder, String name, long value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static final class GroupInput {
        private final String candidateGroupId;
        private final String generatedGroupName;
        private final List<String> orderedPins;
        private final List<String> orderedCells;
        private final List<String> orderedNets;
        private final int representativePathCount;

        private GroupInput(
            String candidateGroupId,
            String generatedGroupName,
            List<String> orderedPins,
            List<String> orderedCells,
            List<String> orderedNets,
            int representativePathCount
        ) {
            this.candidateGroupId = candidateGroupId;
            this.generatedGroupName = generatedGroupName;
            this.orderedPins = orderedPins;
            this.orderedCells = orderedCells;
            this.orderedNets = orderedNets;
            this.representativePathCount = representativePathCount;
        }
    }

    private static final class GroupMapping {
        private final GroupInput input;
        private final Set<String> resolvedPinNames = new LinkedHashSet<>();
        private final Set<String> resolvedCellNames = new LinkedHashSet<>();
        private final Set<String> resolvedNetNames = new LinkedHashSet<>();
        private final Set<String> siteNames = new LinkedHashSet<>();
        private final Set<String> tileNames = new LinkedHashSet<>();
        private final Set<String> netsWithPips = new LinkedHashSet<>();
        private final Set<String> routeTileNames = new LinkedHashSet<>();
        private final Set<String> routePipKeys = new LinkedHashSet<>();
        private final List<Unresolved> unresolvedPins = new ArrayList<>();
        private final List<Unresolved> unresolvedCells = new ArrayList<>();
        private final List<Unresolved> unresolvedNets = new ArrayList<>();
        private final RouteAvailability routeAvailability = new RouteAvailability();

        private GroupMapping(GroupInput input) {
            this.input = input;
        }
    }

    private static final class RouteAvailability {
        private int netsWithPhysicalNet;
        private int netsMissingPhysicalNet;
        private int netsWithPips;
        private int netsWithoutPips;
        private int uniqueRouteTileCount;
        private int uniqueRoutePipCount;
    }

    private static final class Unresolved {
        private final String name;
        private final String reason;

        private Unresolved(String name, String reason) {
            this.name = name;
            this.reason = reason;
        }
    }

    private static final class PinResolution {
        private final SitePinInst sitePin;
        private final String reason;

        private PinResolution(SitePinInst sitePin, String reason) {
            this.sitePin = sitePin;
            this.reason = reason;
        }
    }

    private static final class Summary {
        private int groupsWithUnresolvedObjects;
        private int totalUnresolvedPins;
        private int totalUnresolvedCells;
        private int totalUnresolvedNets;
    }
}
