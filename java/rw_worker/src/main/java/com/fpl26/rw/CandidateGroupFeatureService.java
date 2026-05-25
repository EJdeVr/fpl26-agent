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
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

public final class CandidateGroupFeatureService {
    private static final String MAPPING_SCHEMA_VERSION = "rapidwright_mapping_report_v1";
    private static final String ENRICHMENT_SCHEMA_VERSION = "rapidwright_enrichment_v1";
    private static final String SOURCE = "RapidWright routed DCP";
    private static final String BALANCE_DEFINITION =
        "Interior logic cells only; excludes launch/capture endpoints.";
    private static final String CLOCK_REGION_SPAN_DEFINITION =
        "Distinct RapidWright clock regions touched by resolved candidate-group cells.";
    private static final int CLB_HEADROOM_EXPANSION_TILES = 5;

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
        boolean mappingOnly = JsonSupport.requiredBooleanField(paramsJson, "mapping_only");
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
        String mappingReportFields = buildMappingReportFields(
            targetClock,
            checkpointPath,
            expectedByteCount,
            expectedSha256,
            groups,
            summary
        );
        if (mappingOnly) {
            return mappingReportFields;
        }
        return buildEnrichmentFields(
            design,
            targetClock,
            checkpointPath,
            expectedByteCount,
            expectedSha256,
            groups,
            summary,
            mappingReportFields
        );
    }

    private static GroupInput parseGroupInput(String groupJson) {
        return new GroupInput(
            JsonSupport.requiredStringField(groupJson, "candidate_group_id"),
            JsonSupport.requiredStringField(groupJson, "generated_vivado_path_group_name"),
            JsonSupport.requiredStringField(groupJson, "first_data_source_pin"),
            JsonSupport.stringArrayField(groupJson, "timing_endpoint_pins"),
            JsonSupport.stringArrayField(groupJson, "capture_data_pins"),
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
            result.resolvedCellsByName.put(cellName, cell);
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
            result.resolvedNetsByName.put(netName, net);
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
            result.resolvedPinsByName.put(pinName, resolution.sitePin);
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

    private static GeometryResult computePlacementGeometry(Design design, GroupMapping group) {
        GeometryResult geometry = new GeometryResult();

        SitePinInst launchPin = group.resolvedPinsByName.get(group.input.firstDataSourcePin);
        if (launchPin == null) {
            geometry.launchUnavailableReason = "launch_data_pin_unresolved";
            geometry.diagnostics.add(
                new Diagnostic("launch_data_pin_xy", geometry.launchUnavailableReason)
            );
        } else {
            geometry.launch = coordinateFromSitePin(launchPin);
            if (geometry.launch == null) {
                geometry.launchUnavailableReason = "launch_data_pin_tile_unavailable";
                geometry.diagnostics.add(
                    new Diagnostic("launch_data_pin_xy", geometry.launchUnavailableReason)
                );
            }
        }

        List<String> captureEndpointPins = captureEndpointPinNames(group.input);
        List<Coordinate> captureCoordinates = new ArrayList<>();
        boolean unresolvedCapturePin = false;
        for (String pinName : captureEndpointPins) {
            SitePinInst capturePin = group.resolvedPinsByName.get(pinName);
            Coordinate captureCoordinate =
                capturePin == null ? null : coordinateFromSitePin(capturePin);
            if (captureCoordinate == null) {
                unresolvedCapturePin = true;
                geometry.diagnostics.add(
                    new Diagnostic("capture_data_pin_centroid_xy", "capture_endpoint_pin_unresolved")
                );
            } else {
                captureCoordinates.add(captureCoordinate);
            }
        }
        if (captureEndpointPins.isEmpty()) {
            geometry.captureUnavailableReason = "no_capture_endpoint_pins_in_payload";
        } else if (unresolvedCapturePin) {
            geometry.captureUnavailableReason = "capture_endpoint_pin_unresolved";
        } else if (captureCoordinates.isEmpty()) {
            geometry.captureUnavailableReason = "no_resolved_capture_endpoint_pins";
        } else {
            geometry.captureCentroid = Coordinate.centroid(captureCoordinates);
            geometry.captureSpreadTiles = maxManhattanDistance(captureCoordinates);
        }
        if (geometry.captureUnavailableReason != null) {
            geometry.diagnostics.add(
                new Diagnostic("capture_data_pin_centroid_xy", geometry.captureUnavailableReason)
            );
        }

        if (geometry.launch != null && geometry.captureCentroid != null) {
            geometry.sourceToCaptureDistanceTiles =
                manhattanDistance(geometry.launch, geometry.captureCentroid);
            geometry.endpointMidpoint = Coordinate.midpoint(geometry.launch, geometry.captureCentroid);
        }

        BBox cellBbox = new BBox();
        List<CellCoordinate> interiorCoordinates = new ArrayList<>();
        Set<String> endpointCellNames = endpointCellNames(group.input);
        Set<String> clockRegions = new LinkedHashSet<>();
        for (Map.Entry<String, Cell> entry : group.resolvedCellsByName.entrySet()) {
            Cell cell = entry.getValue();
            Tile tile = cell.getTile();
            if (tile == null) {
                continue;
            }
            cellBbox.include(tile);
            String clockRegion = clockRegionName(cell);
            if (clockRegion != null && !clockRegion.isBlank()) {
                clockRegions.add(clockRegion);
            }
            if (!endpointCellNames.contains(entry.getKey())) {
                interiorCoordinates.add(new CellCoordinate(entry.getKey(), coordinateFromTile(tile)));
            }
        }
        geometry.cellBbox = cellBbox.hasAny() ? cellBbox : null;
        geometry.clockRegionSpan = clockRegions.size();
        if (geometry.cellBbox == null) {
            geometry.cellBboxUnavailableReason = "no_resolved_candidate_cells_with_tiles";
            geometry.diagnostics.add(
                new Diagnostic("cell_bbox_tiles", geometry.cellBboxUnavailableReason)
            );
        }

        if (interiorCoordinates.isEmpty()) {
            geometry.interiorUnavailableReason = "no_interior_logic_cells";
            geometry.balanceUnavailableReason = geometry.interiorUnavailableReason;
            geometry.diagnostics.add(
                new Diagnostic("interior_logic_centroid_xy", geometry.interiorUnavailableReason)
            );
        } else {
            List<Coordinate> interiorPoints = new ArrayList<>();
            for (CellCoordinate coordinate : interiorCoordinates) {
                interiorPoints.add(coordinate.coordinate);
            }
            geometry.interiorCentroid = Coordinate.centroid(interiorPoints);
            if (geometry.launch == null || geometry.captureCentroid == null) {
                geometry.balanceUnavailableReason = "launch_or_capture_geometry_unavailable";
            } else {
                geometry.logicBalance = computeLogicBalance(
                    geometry.launch,
                    geometry.captureCentroid,
                    geometry.interiorCentroid,
                    interiorCoordinates
                );
            }
        }

        geometry.clbHeadroom = computeClbHeadroom(design, geometry.cellBbox);
        geometry.endpointMix = computeEndpointMix(group, endpointPinNames(group.input));
        return geometry;
    }

    private static LogicBalance computeLogicBalance(
        Coordinate launch,
        Coordinate capture,
        Coordinate interiorCentroid,
        List<CellCoordinate> interiorCells
    ) {
        double dx = capture.x - launch.x;
        double dy = capture.y - launch.y;
        double lengthSquared = dx * dx + dy * dy;
        double alongFraction = projectionFraction(launch, dx, dy, lengthSquared, interiorCentroid);
        double perpendicularOffset;
        if (lengthSquared == 0.0) {
            perpendicularOffset = euclideanDistance(interiorCentroid, launch);
        } else {
            double cross =
                Math.abs(dx * (launch.y - interiorCentroid.y) - (launch.x - interiorCentroid.x) * dy);
            perpendicularOffset = cross / Math.sqrt(lengthSquared);
        }
        int sourceSideCount = 0;
        for (CellCoordinate cell : interiorCells) {
            double fraction = projectionFraction(launch, dx, dy, lengthSquared, cell.coordinate);
            if (fraction < 0.5) {
                sourceSideCount++;
            }
        }
        int cellCount = interiorCells.size();
        LogicBalance balance = new LogicBalance();
        balance.alongLaunchToCaptureFraction = clamp01(alongFraction);
        balance.perpendicularOffsetTiles = perpendicularOffset;
        balance.sourceSideCellFraction = (double) sourceSideCount / (double) cellCount;
        balance.sinkSideCellFraction = (double) (cellCount - sourceSideCount) / (double) cellCount;
        return balance;
    }

    private static ClbHeadroom computeClbHeadroom(Design design, BBox cellBbox) {
        ClbHeadroom headroom = new ClbHeadroom();
        if (cellBbox == null || !cellBbox.hasAny()) {
            headroom.unavailableReason = "cell_bbox_unavailable";
            return headroom;
        }
        BBox expanded = cellBbox.expanded(CLB_HEADROOM_EXPANSION_TILES);
        headroom.expandedBbox = expanded;
        for (Site site : design.getDevice().getAllSites()) {
            if (!isClbLikeSite(site)) {
                continue;
            }
            Tile tile = site.getTile();
            if (tile == null || !expanded.contains(tile)) {
                continue;
            }
            headroom.availableClbLikeSites++;
            if (design.getSiteInstFromSite(site) != null) {
                headroom.occupiedClbLikeSites++;
            }
        }
        if (headroom.availableClbLikeSites <= 0) {
            headroom.unavailableReason = "no_clb_like_sites_in_expanded_bbox";
            return headroom;
        }
        double raw =
            (double) (headroom.availableClbLikeSites - headroom.occupiedClbLikeSites)
                / (double) headroom.availableClbLikeSites;
        headroom.value = clamp01(raw);
        return headroom;
    }

    private static EndpointMix computeEndpointMix(GroupMapping group, List<String> endpointPins) {
        EndpointMix mix = new EndpointMix();
        for (String pinName : endpointPins) {
            String cellName = cellNameFromPin(pinName);
            Cell cell = cellName == null ? null : group.resolvedCellsByName.get(cellName);
            String classification = classifyEndpointCell(cell);
            if (classification == null) {
                mix.unclassifiedEndpointCount++;
                continue;
            }
            mix.classifiedEndpointCount++;
            switch (classification) {
                case "clb":
                    mix.clbCount++;
                    break;
                case "bram":
                    mix.bramCount++;
                    break;
                case "dsp":
                    mix.dspCount++;
                    break;
                case "uram":
                    mix.uramCount++;
                    break;
                default:
                    mix.unclassifiedEndpointCount++;
                    mix.classifiedEndpointCount--;
                    break;
            }
        }
        if (mix.classifiedEndpointCount == 0) {
            mix.unavailableReason = "no_classified_endpoint_cells";
        }
        return mix;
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

    private static Coordinate coordinateFromSitePin(SitePinInst pin) {
        Tile tile = pin.getTile();
        return tile == null ? null : coordinateFromTile(tile);
    }

    private static Coordinate coordinateFromTile(Tile tile) {
        return new Coordinate(tile.getColumn(), tile.getRow());
    }

    private static List<String> endpointPinNames(GroupInput input) {
        List<String> values = new ArrayList<>();
        values.add(input.firstDataSourcePin);
        values.addAll(input.timingEndpointPins);
        values.addAll(input.captureDataPins);
        return uniqueOrdered(values);
    }

    private static List<String> captureEndpointPinNames(GroupInput input) {
        List<String> values = new ArrayList<>();
        values.addAll(input.timingEndpointPins);
        values.addAll(input.captureDataPins);
        return uniqueOrdered(values);
    }

    private static Set<String> endpointCellNames(GroupInput input) {
        Set<String> result = new LinkedHashSet<>();
        for (String pinName : endpointPinNames(input)) {
            String cellName = cellNameFromPin(pinName);
            if (cellName != null && !cellName.isBlank()) {
                result.add(cellName);
            }
        }
        return result;
    }

    private static String cellNameFromPin(String pinName) {
        if (pinName == null) {
            return null;
        }
        int slashIndex = pinName.lastIndexOf('/');
        if (slashIndex <= 0) {
            return null;
        }
        return pinName.substring(0, slashIndex);
    }

    private static double maxManhattanDistance(List<Coordinate> coordinates) {
        if (coordinates.size() < 2) {
            return 0.0;
        }
        double max = 0.0;
        for (int left = 0; left < coordinates.size(); left++) {
            for (int right = left + 1; right < coordinates.size(); right++) {
                max = Math.max(max, manhattanDistance(coordinates.get(left), coordinates.get(right)));
            }
        }
        return max;
    }

    private static double manhattanDistance(Coordinate left, Coordinate right) {
        return Math.abs(left.x - right.x) + Math.abs(left.y - right.y);
    }

    private static double euclideanDistance(Coordinate left, Coordinate right) {
        double dx = left.x - right.x;
        double dy = left.y - right.y;
        return Math.sqrt(dx * dx + dy * dy);
    }

    private static double projectionFraction(
        Coordinate launch,
        double dx,
        double dy,
        double lengthSquared,
        Coordinate point
    ) {
        if (lengthSquared == 0.0) {
            return 0.5;
        }
        return ((point.x - launch.x) * dx + (point.y - launch.y) * dy) / lengthSquared;
    }

    private static double clamp01(double value) {
        if (value < 0.0) {
            return 0.0;
        }
        if (value > 1.0) {
            return 1.0;
        }
        return value;
    }

    private static String clockRegionName(Cell cell) {
        Tile tile = cell.getTile();
        if (tile != null && tile.getClockRegion() != null) {
            return String.valueOf(tile.getClockRegion());
        }
        Site site = cell.getSite();
        if (site != null && site.getClockRegion() != null) {
            return String.valueOf(site.getClockRegion());
        }
        return null;
    }

    private static boolean isClbLikeSite(Site site) {
        return site != null
            && site.getSiteTypeEnum() != null
            && site.getSiteTypeEnum().name().toUpperCase(Locale.ROOT).contains("SLICE");
    }

    private static String classifyEndpointCell(Cell cell) {
        if (cell == null) {
            return null;
        }
        String primitiveType = cell.getType() == null
            ? ""
            : cell.getType().toUpperCase(Locale.ROOT);
        Site site = cell.getSite();
        String siteType = site == null || site.getSiteTypeEnum() == null
            ? ""
            : site.getSiteTypeEnum().name().toUpperCase(Locale.ROOT);
        String combined = primitiveType + " " + siteType;
        if (combined.contains("URAM")) {
            return "uram";
        }
        if (combined.contains("DSP")) {
            return "dsp";
        }
        if (combined.contains("RAMB") || combined.contains("BRAM") || combined.contains("FIFO")) {
            return "bram";
        }
        if (
            combined.contains("SLICE")
                || combined.contains("LUT")
                || primitiveType.startsWith("FD")
                || combined.contains("CARRY")
                || combined.contains("MUX")
        ) {
            return "clb";
        }
        return null;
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

    private static String buildMappingReportFields(
        String targetClock,
        Path checkpointPath,
        long expectedByteCount,
        String expectedSha256,
        List<GroupMapping> groups,
        Summary summary
    ) {
        StringBuilder builder = new StringBuilder();
        appendStringField(builder, "schema_version", MAPPING_SCHEMA_VERSION);
        appendStringField(builder, "source", SOURCE);
        appendStringField(builder, "target_clock", targetClock);
        appendCheckpointIdentity(builder, checkpointPath, expectedByteCount, expectedSha256);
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
        appendSummary(builder, summary);
        return builder.toString();
    }

    private static String buildEnrichmentFields(
        Design design,
        String targetClock,
        Path checkpointPath,
        long expectedByteCount,
        String expectedSha256,
        List<GroupMapping> groups,
        Summary summary,
        String mappingReportFields
    ) {
        List<GeometryResult> geometries = new ArrayList<>();
        int groupsWithCompleteEndpointGeometry = 0;
        int groupsWithGeometryDiagnostics = 0;
        for (GroupMapping group : groups) {
            GeometryResult geometry = computePlacementGeometry(design, group);
            geometries.add(geometry);
            if (geometry.launch != null && geometry.captureCentroid != null) {
                groupsWithCompleteEndpointGeometry++;
            }
            if (!geometry.diagnostics.isEmpty()) {
                groupsWithGeometryDiagnostics++;
            }
        }

        StringBuilder builder = new StringBuilder();
        appendStringField(builder, "schema_version", ENRICHMENT_SCHEMA_VERSION);
        appendStringField(builder, "source", SOURCE);
        appendStringField(builder, "target_clock", targetClock);
        appendCheckpointIdentity(builder, checkpointPath, expectedByteCount, expectedSha256);
        appendFieldName(builder, "mapping_report");
        builder.append("{").append(mappingReportFields).append("}");
        appendIntField(builder, "candidate_group_count", groups.size());
        appendFieldName(builder, "candidate_groups");
        builder.append("[");
        for (int index = 0; index < groups.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            appendEnrichmentGroup(builder, groups.get(index), geometries.get(index));
        }
        builder.append("]");
        appendFieldName(builder, "summary");
        builder.append("{");
        appendIntField(builder, "groups_with_unresolved_objects", summary.groupsWithUnresolvedObjects);
        appendIntField(builder, "total_unresolved_pins", summary.totalUnresolvedPins);
        appendIntField(builder, "total_unresolved_cells", summary.totalUnresolvedCells);
        appendIntField(builder, "total_unresolved_nets", summary.totalUnresolvedNets);
        appendIntField(
            builder,
            "groups_with_complete_endpoint_geometry",
            groupsWithCompleteEndpointGeometry
        );
        appendIntField(builder, "groups_with_geometry_diagnostics", groupsWithGeometryDiagnostics);
        builder.append("}");
        return builder.toString();
    }

    private static void appendCheckpointIdentity(
        StringBuilder builder,
        Path checkpointPath,
        long byteCount,
        String sha256
    ) {
        appendFieldName(builder, "checkpoint_identity");
        builder.append("{");
        appendStringField(builder, "path", checkpointPath.toString());
        appendLongField(builder, "byte_count", byteCount);
        appendStringField(builder, "sha256", sha256);
        builder.append("}");
    }

    private static void appendSummary(StringBuilder builder, Summary summary) {
        appendFieldName(builder, "summary");
        builder.append("{");
        appendIntField(builder, "groups_with_unresolved_objects", summary.groupsWithUnresolvedObjects);
        appendIntField(builder, "total_unresolved_pins", summary.totalUnresolvedPins);
        appendIntField(builder, "total_unresolved_cells", summary.totalUnresolvedCells);
        appendIntField(builder, "total_unresolved_nets", summary.totalUnresolvedNets);
        builder.append("}");
    }

    private static void appendGroup(StringBuilder builder, GroupMapping group) {
        builder.append("{");
        appendGroupFields(builder, group);
        builder.append("}");
    }

    private static void appendEnrichmentGroup(
        StringBuilder builder,
        GroupMapping group,
        GeometryResult geometry
    ) {
        builder.append("{");
        appendStringField(builder, "candidate_group_id", group.input.candidateGroupId);
        appendStringField(
            builder,
            "generated_vivado_path_group_name",
            group.input.generatedGroupName
        );
        appendFieldName(builder, "mapping");
        builder.append("{");
        appendGroupFields(builder, group);
        builder.append("}");
        appendFieldName(builder, "geometry");
        appendGeometry(builder, geometry);
        builder.append("}");
    }

    private static void appendGroupFields(StringBuilder builder, GroupMapping group) {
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
    }

    private static void appendGeometry(StringBuilder builder, GeometryResult geometry) {
        builder.append("{");
        appendStringField(builder, "source", SOURCE);
        appendCoordinateOrUnavailable(
            builder,
            "launch_data_pin_xy",
            geometry.launch,
            geometry.launchUnavailableReason
        );
        appendCoordinateOrUnavailable(
            builder,
            "capture_data_pin_centroid_xy",
            geometry.captureCentroid,
            geometry.captureUnavailableReason
        );
        appendNumberOrUnavailable(
            builder,
            "capture_data_pin_spread_tiles",
            geometry.captureSpreadTiles,
            geometry.captureUnavailableReason
        );
        String endpointReason =
            geometry.launchUnavailableReason != null
                ? geometry.launchUnavailableReason
                : geometry.captureUnavailableReason;
        appendNumberOrUnavailable(
            builder,
            "source_to_capture_centroid_distance_tiles",
            geometry.sourceToCaptureDistanceTiles,
            endpointReason
        );
        appendCoordinateOrUnavailable(
            builder,
            "endpoint_midpoint_xy",
            geometry.endpointMidpoint,
            endpointReason
        );
        if (geometry.cellBbox == null) {
            appendUnavailableField(builder, "cell_bbox_tiles", geometry.cellBboxUnavailableReason);
        } else {
            appendFieldName(builder, "cell_bbox_tiles");
            appendBbox(builder, geometry.cellBbox);
        }
        appendCoordinateOrUnavailable(
            builder,
            "interior_logic_centroid_xy",
            geometry.interiorCentroid,
            geometry.interiorUnavailableReason
        );
        appendFieldName(builder, "logic_placement_balance");
        appendLogicBalance(builder, geometry.logicBalance, geometry.balanceUnavailableReason);
        appendIntField(builder, "clock_region_span", geometry.clockRegionSpan);
        appendStringField(builder, "clock_region_span_definition", CLOCK_REGION_SPAN_DEFINITION);
        appendClbHeadroom(builder, geometry.clbHeadroom);
        appendEndpointMix(builder, geometry.endpointMix);
        appendDiagnostics(builder, geometry.diagnostics);
        builder.append("}");
    }

    private static void appendCoordinateOrUnavailable(
        StringBuilder builder,
        String fieldName,
        Coordinate coordinate,
        String reason
    ) {
        if (coordinate == null) {
            appendUnavailableField(builder, fieldName, reason);
            return;
        }
        appendFieldName(builder, fieldName);
        builder.append("[")
            .append(numberJson(coordinate.x))
            .append(",")
            .append(numberJson(coordinate.y))
            .append("]");
    }

    private static void appendNumberOrUnavailable(
        StringBuilder builder,
        String fieldName,
        Double value,
        String reason
    ) {
        if (value == null) {
            appendUnavailableField(builder, fieldName, reason);
            return;
        }
        appendDoubleField(builder, fieldName, value);
    }

    private static void appendLogicBalance(
        StringBuilder builder,
        LogicBalance balance,
        String unavailableReason
    ) {
        builder.append("{");
        appendStringField(builder, "definition", BALANCE_DEFINITION);
        if (balance == null) {
            appendBooleanField(builder, "available", false);
            appendStringField(
                builder,
                "reason",
                unavailableReason == null ? "logic_balance_unavailable" : unavailableReason
            );
        } else {
            appendBooleanField(builder, "available", true);
            appendDoubleField(
                builder,
                "along_launch_to_capture_fraction",
                balance.alongLaunchToCaptureFraction
            );
            appendDoubleField(
                builder,
                "perpendicular_offset_tiles",
                balance.perpendicularOffsetTiles
            );
            appendDoubleField(
                builder,
                "source_side_cell_fraction",
                balance.sourceSideCellFraction
            );
            appendDoubleField(
                builder,
                "sink_side_cell_fraction",
                balance.sinkSideCellFraction
            );
        }
        builder.append("}");
    }

    private static void appendClbHeadroom(StringBuilder builder, ClbHeadroom headroom) {
        if (headroom == null || headroom.value == null) {
            appendUnavailableField(
                builder,
                "clb_site_headroom_in_expanded_bbox",
                headroom == null ? "clb_headroom_unavailable" : headroom.unavailableReason
            );
            return;
        }
        appendDoubleField(builder, "clb_site_headroom_in_expanded_bbox", headroom.value);
        appendFieldName(builder, "clb_site_headroom_details");
        builder.append("{");
        appendStringField(
            builder,
            "definition",
            "CLB-like sites in cell bbox expanded by "
                + CLB_HEADROOM_EXPANSION_TILES
                + " tile columns/rows; value=(available-occupied)/available."
        );
        appendIntField(builder, "expansion_tiles", CLB_HEADROOM_EXPANSION_TILES);
        appendIntField(builder, "available_clb_like_sites", headroom.availableClbLikeSites);
        appendIntField(builder, "occupied_clb_like_sites", headroom.occupiedClbLikeSites);
        appendFieldName(builder, "expanded_bbox_tiles");
        appendBbox(builder, headroom.expandedBbox);
        builder.append("}");
    }

    private static void appendEndpointMix(StringBuilder builder, EndpointMix mix) {
        appendFieldName(builder, "hard_block_endpoint_mix");
        builder.append("{");
        if (mix.classifiedEndpointCount <= 0) {
            appendDoubleField(builder, "clb", 0.0);
            appendDoubleField(builder, "bram", 0.0);
            appendDoubleField(builder, "dsp", 0.0);
            appendDoubleField(builder, "uram", 0.0);
            appendIntField(builder, "classified_endpoint_count", 0);
            appendIntField(builder, "unclassified_endpoint_count", mix.unclassifiedEndpointCount);
            appendBooleanField(builder, "available", false);
            appendStringField(builder, "reason", mix.unavailableReason);
            builder.append("}");
            return;
        }
        double count = mix.classifiedEndpointCount;
        appendDoubleField(builder, "clb", mix.clbCount / count);
        appendDoubleField(builder, "bram", mix.bramCount / count);
        appendDoubleField(builder, "dsp", mix.dspCount / count);
        appendDoubleField(builder, "uram", mix.uramCount / count);
        appendIntField(builder, "classified_endpoint_count", mix.classifiedEndpointCount);
        appendIntField(builder, "unclassified_endpoint_count", mix.unclassifiedEndpointCount);
        appendBooleanField(builder, "available", true);
        builder.append("}");
    }

    private static void appendDiagnostics(StringBuilder builder, List<Diagnostic> diagnostics) {
        appendFieldName(builder, "diagnostics");
        builder.append("[");
        for (int index = 0; index < diagnostics.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            Diagnostic diagnostic = diagnostics.get(index);
            builder.append("{");
            appendStringField(builder, "field", diagnostic.field);
            appendStringField(builder, "reason", diagnostic.reason);
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendBbox(StringBuilder builder, BBox bbox) {
        builder.append("{");
        appendIntField(builder, "xmin", bbox.xmin);
        appendIntField(builder, "xmax", bbox.xmax);
        appendIntField(builder, "ymin", bbox.ymin);
        appendIntField(builder, "ymax", bbox.ymax);
        appendIntField(builder, "area_tiles2", bbox.areaTiles2());
        builder.append("}");
    }

    private static void appendUnavailableField(StringBuilder builder, String fieldName, String reason) {
        appendFieldName(builder, fieldName);
        builder.append("{");
        appendBooleanField(builder, "available", false);
        appendStringField(builder, "reason", reason == null ? "unavailable" : reason);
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
        builder.append("\"").append(JsonSupport.escape(value == null ? "" : value)).append("\"");
    }

    private static void appendBooleanField(StringBuilder builder, String name, boolean value) {
        appendFieldName(builder, name);
        builder.append(value ? "true" : "false");
    }

    private static void appendIntField(StringBuilder builder, String name, int value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static void appendLongField(StringBuilder builder, String name, long value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static void appendDoubleField(StringBuilder builder, String name, double value) {
        appendFieldName(builder, name);
        builder.append(numberJson(value));
    }

    private static String numberJson(double value) {
        if (!Double.isFinite(value)) {
            throw new IllegalArgumentException("RapidWright enrichment produced non-finite geometry");
        }
        double rounded = Math.rint(value * 1_000_000.0) / 1_000_000.0;
        if (Math.abs(rounded) == 0.0) {
            rounded = 0.0;
        }
        if (Math.rint(rounded) == rounded) {
            return Long.toString((long) rounded);
        }
        String text = String.format(Locale.ROOT, "%.6f", rounded);
        while (text.contains(".") && text.endsWith("0")) {
            text = text.substring(0, text.length() - 1);
        }
        if (text.endsWith(".")) {
            text = text.substring(0, text.length() - 1);
        }
        return text;
    }

    private static final class GroupInput {
        private final String candidateGroupId;
        private final String generatedGroupName;
        private final String firstDataSourcePin;
        private final List<String> timingEndpointPins;
        private final List<String> captureDataPins;
        private final List<String> orderedPins;
        private final List<String> orderedCells;
        private final List<String> orderedNets;
        private final int representativePathCount;

        private GroupInput(
            String candidateGroupId,
            String generatedGroupName,
            String firstDataSourcePin,
            List<String> timingEndpointPins,
            List<String> captureDataPins,
            List<String> orderedPins,
            List<String> orderedCells,
            List<String> orderedNets,
            int representativePathCount
        ) {
            this.candidateGroupId = candidateGroupId;
            this.generatedGroupName = generatedGroupName;
            this.firstDataSourcePin = firstDataSourcePin;
            this.timingEndpointPins = timingEndpointPins;
            this.captureDataPins = captureDataPins;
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
        private final Map<String, Cell> resolvedCellsByName = new LinkedHashMap<>();
        private final Map<String, Net> resolvedNetsByName = new LinkedHashMap<>();
        private final Map<String, SitePinInst> resolvedPinsByName = new LinkedHashMap<>();
        private final List<Unresolved> unresolvedPins = new ArrayList<>();
        private final List<Unresolved> unresolvedCells = new ArrayList<>();
        private final List<Unresolved> unresolvedNets = new ArrayList<>();
        private final RouteAvailability routeAvailability = new RouteAvailability();

        private GroupMapping(GroupInput input) {
            this.input = input;
        }
    }

    private static final class GeometryResult {
        private Coordinate launch;
        private String launchUnavailableReason;
        private Coordinate captureCentroid;
        private String captureUnavailableReason;
        private Double captureSpreadTiles;
        private Double sourceToCaptureDistanceTiles;
        private Coordinate endpointMidpoint;
        private BBox cellBbox;
        private String cellBboxUnavailableReason;
        private Coordinate interiorCentroid;
        private String interiorUnavailableReason;
        private LogicBalance logicBalance;
        private String balanceUnavailableReason;
        private int clockRegionSpan;
        private ClbHeadroom clbHeadroom;
        private EndpointMix endpointMix;
        private final List<Diagnostic> diagnostics = new ArrayList<>();
    }

    private static final class Coordinate {
        private final double x;
        private final double y;

        private Coordinate(double x, double y) {
            this.x = x;
            this.y = y;
        }

        private static Coordinate centroid(List<Coordinate> coordinates) {
            double sumX = 0.0;
            double sumY = 0.0;
            for (Coordinate coordinate : coordinates) {
                sumX += coordinate.x;
                sumY += coordinate.y;
            }
            return new Coordinate(sumX / coordinates.size(), sumY / coordinates.size());
        }

        private static Coordinate midpoint(Coordinate left, Coordinate right) {
            return new Coordinate((left.x + right.x) / 2.0, (left.y + right.y) / 2.0);
        }
    }

    private static final class CellCoordinate {
        private final String cellName;
        private final Coordinate coordinate;

        private CellCoordinate(String cellName, Coordinate coordinate) {
            this.cellName = cellName;
            this.coordinate = coordinate;
        }
    }

    private static final class BBox {
        private int xmin = Integer.MAX_VALUE;
        private int xmax = Integer.MIN_VALUE;
        private int ymin = Integer.MAX_VALUE;
        private int ymax = Integer.MIN_VALUE;

        private void include(Tile tile) {
            include(tile.getColumn(), tile.getRow());
        }

        private void include(int x, int y) {
            xmin = Math.min(xmin, x);
            xmax = Math.max(xmax, x);
            ymin = Math.min(ymin, y);
            ymax = Math.max(ymax, y);
        }

        private boolean hasAny() {
            return xmin <= xmax && ymin <= ymax;
        }

        private boolean contains(Tile tile) {
            if (!hasAny()) {
                return false;
            }
            int x = tile.getColumn();
            int y = tile.getRow();
            return x >= xmin && x <= xmax && y >= ymin && y <= ymax;
        }

        private BBox expanded(int margin) {
            BBox expanded = new BBox();
            expanded.include(xmin - margin, ymin - margin);
            expanded.include(xmax + margin, ymax + margin);
            return expanded;
        }

        private int areaTiles2() {
            if (!hasAny()) {
                return 0;
            }
            return (xmax - xmin + 1) * (ymax - ymin + 1);
        }
    }

    private static final class LogicBalance {
        private double alongLaunchToCaptureFraction;
        private double perpendicularOffsetTiles;
        private double sourceSideCellFraction;
        private double sinkSideCellFraction;
    }

    private static final class ClbHeadroom {
        private Double value;
        private String unavailableReason;
        private BBox expandedBbox;
        private int availableClbLikeSites;
        private int occupiedClbLikeSites;
    }

    private static final class EndpointMix {
        private int clbCount;
        private int bramCount;
        private int dspCount;
        private int uramCount;
        private int classifiedEndpointCount;
        private int unclassifiedEndpointCount;
        private String unavailableReason = "no_classified_endpoint_cells";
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

    private static final class Diagnostic {
        private final String field;
        private final String reason;

        private Diagnostic(String field, String reason) {
            this.field = field;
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
