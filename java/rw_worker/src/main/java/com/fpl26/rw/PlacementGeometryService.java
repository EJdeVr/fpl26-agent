package com.fpl26.rw;
import static com.fpl26.rw.CandidateGroupConstants.*;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.Node;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.Tile;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
final class PlacementGeometryService {
    GeometryResult compute(
            Design design,
            DcpAnalysisCache analysisCache,
            GroupMapping group,
            EnrichmentOptions options
        ) {
            GeometryResult geometry = new GeometryResult();
            Coordinate launchCoordinate = resolveSeedCoordinate(
                design,
                analysisCache,
                group,
                group.input.firstDataSourcePin
            );
            if (launchCoordinate == null) {
                geometry.launchUnavailableReason = "launch_data_pin_unresolved";
                geometry.diagnostics.add(
                    new Diagnostic("launch_data_pin_xy", geometry.launchUnavailableReason)
                );
            } else {
                geometry.launch = launchCoordinate;
            }
            List<String> captureEndpointPins = CandidateGroupMapper.captureEndpointPinNames(group.input);
            List<Coordinate> captureCoordinates = new ArrayList<>();
            boolean unresolvedCapturePin = false;
            int unresolvedCapturePinCount = 0;
            for (String pinName : captureEndpointPins) {
                Coordinate captureCoordinate = resolveSeedCoordinate(
                    design,
                    analysisCache,
                    group,
                    pinName
                );
                if (captureCoordinate == null) {
                    unresolvedCapturePin = true;
                    unresolvedCapturePinCount++;
                    geometry.diagnostics.add(
                        new Diagnostic("capture_data_pin_centroid_xy", "capture_endpoint_pin_unresolved")
                    );
                } else {
                    captureCoordinates.add(captureCoordinate);
                }
            }
            geometry.captureEndpointPinCount = captureEndpointPins.size();
            geometry.resolvedCaptureEndpointPinCount = captureCoordinates.size();
            geometry.unresolvedCaptureEndpointPinCount = unresolvedCapturePinCount;
            if (captureEndpointPins.isEmpty()) {
                geometry.captureUnavailableReason = "no_capture_endpoint_pins_in_payload";
            } else if (captureCoordinates.isEmpty()) {
                geometry.captureUnavailableReason = "no_resolved_capture_endpoint_pins";
            } else {
                geometry.captureCentroid = Coordinate.centroid(captureCoordinates);
                geometry.captureSpreadTiles = maxManhattanDistance(captureCoordinates);
                if (unresolvedCapturePin) {
                    geometry.diagnostics.add(
                        new Diagnostic(
                            "capture_data_pin_centroid_xy",
                            "partial_capture_endpoint_pin_unresolved"
                        )
                    );
                }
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
            Set<String> endpointCellNames = CandidateGroupMapper.endpointCellNames(group.input);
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
                    interiorCoordinates.add(new CellCoordinate(entry.getKey(), CandidateGroupMapper.coordinateFromTile(tile)));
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
                populateDegenerateInteriorGeometry(geometry);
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
            geometry.clbHeadroom = computeClbHeadroom(
                design,
                geometry.cellBbox,
                options.clbHeadroomExpansionTiles
            );
        geometry.endpointMix = computeEndpointMix(
            group,
            CandidateGroupMapper.endpointPinNames(group.input)
        );
            return geometry;
        }
    GeometryResult computeForSeedPath(
            Design design,
            DcpAnalysisCache analysisCache,
            GroupMapping group,
            SeedPathInput seedPath,
            EnrichmentOptions options
        ) {
            GeometryResult geometry = new GeometryResult();
            Coordinate launchCoordinate = resolveSeedCoordinate(
                design,
                analysisCache,
                group,
                seedPath.firstDataSourcePin
            );
            if (launchCoordinate == null) {
                geometry.launchUnavailableReason = "launch_data_pin_unresolved";
                geometry.diagnostics.add(
                    new Diagnostic("launch_data_pin_xy", geometry.launchUnavailableReason)
                );
            } else {
                geometry.launch = launchCoordinate;
            }

            List<String> capturePins = CandidateGroupMapper.uniqueOrdered(
                List.of(seedPath.timingEndpointPin, seedPath.captureDataPin)
            );
            List<Coordinate> captureCoordinates = new ArrayList<>();
            int unresolvedCapturePinCount = 0;
            for (String pinName : capturePins) {
                Coordinate captureCoordinate = resolveSeedCoordinate(
                    design,
                    analysisCache,
                    group,
                    pinName
                );
                if (captureCoordinate == null) {
                    unresolvedCapturePinCount++;
                    geometry.diagnostics.add(
                        new Diagnostic("capture_data_pin_centroid_xy", "capture_endpoint_pin_unresolved")
                    );
                } else {
                    captureCoordinates.add(captureCoordinate);
                }
            }
            geometry.captureEndpointPinCount = capturePins.size();
            geometry.resolvedCaptureEndpointPinCount = captureCoordinates.size();
            geometry.unresolvedCaptureEndpointPinCount = unresolvedCapturePinCount;
            if (captureCoordinates.isEmpty()) {
                geometry.captureUnavailableReason = "no_resolved_capture_endpoint_pins";
                geometry.diagnostics.add(
                    new Diagnostic("capture_data_pin_centroid_xy", geometry.captureUnavailableReason)
                );
            } else {
                geometry.captureCentroid = Coordinate.centroid(captureCoordinates);
                geometry.captureSpreadTiles = maxManhattanDistance(captureCoordinates);
            }
            if (geometry.launch != null && geometry.captureCentroid != null) {
                geometry.sourceToCaptureDistanceTiles =
                    manhattanDistance(geometry.launch, geometry.captureCentroid);
                geometry.endpointMidpoint = Coordinate.midpoint(geometry.launch, geometry.captureCentroid);
            }

            Set<String> endpointCellNames = new LinkedHashSet<>();
            for (String pinName : List.of(
                seedPath.firstDataSourcePin,
                seedPath.timingStartpointPin,
                seedPath.timingEndpointPin,
                seedPath.captureDataPin
            )) {
                String cellName = CandidateGroupMapper.cellNameFromPin(pinName);
                if (cellName != null && !cellName.isBlank()) {
                    endpointCellNames.add(cellName);
                }
            }
            List<CellCoordinate> interiorCoordinates = new ArrayList<>();
            for (String pinName : seedPath.orderedPins) {
                String cellName = CandidateGroupMapper.cellNameFromPin(pinName);
                if (cellName == null || cellName.isBlank() || endpointCellNames.contains(cellName)) {
                    continue;
                }
                Cell cell = group.resolvedCellsByName.get(cellName);
                if (cell == null) {
                    cell = analysisCache.cellByName(design, cellName);
                }
                Tile tile = cell == null ? null : cell.getTile();
                if (tile == null) {
                    continue;
                }
                interiorCoordinates.add(
                    new CellCoordinate(cellName, CandidateGroupMapper.coordinateFromTile(tile))
                );
            }
            if (interiorCoordinates.isEmpty()) {
                geometry.interiorUnavailableReason = "no_interior_logic_cells";
                geometry.balanceUnavailableReason = geometry.interiorUnavailableReason;
                geometry.diagnostics.add(
                    new Diagnostic("interior_logic_centroid_xy", geometry.interiorUnavailableReason)
                );
                populateDegenerateInteriorGeometry(geometry);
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
            return geometry;
        }

    private static void populateDegenerateInteriorGeometry(GeometryResult geometry) {
            if (geometry.launch == null || geometry.captureCentroid == null) {
                return;
            }
            geometry.interiorCentroid = geometry.endpointMidpoint != null
                ? geometry.endpointMidpoint
                : Coordinate.midpoint(geometry.launch, geometry.captureCentroid);
            LogicBalance balance = new LogicBalance();
            balance.alongLaunchToCaptureFraction = 0.5;
            balance.perpendicularOffsetTiles = 0.0;
            balance.sourceSideCellFraction = 0.5;
            balance.sinkSideCellFraction = 0.5;
            geometry.logicBalance = balance;
        }

    private static Coordinate resolveSeedCoordinate(
            Design design,
            DcpAnalysisCache analysisCache,
            GroupMapping group,
            String pinName
        ) {
            SitePinInst pin = resolveSeedPin(design, analysisCache, group, pinName);
            if (pin != null) {
                Coordinate coordinate = CandidateGroupMapper.coordinateFromSitePin(pin);
                if (coordinate != null) {
                    return coordinate;
                }
            }
            String cellName = CandidateGroupMapper.cellNameFromPin(pinName);
            if (cellName == null || cellName.isBlank()) {
                return null;
            }
            Cell cell = group.resolvedCellsByName.get(cellName);
            if (cell == null) {
                cell = analysisCache.cellByName(design, cellName);
            }
            Tile tile = cell == null ? null : cell.getTile();
            return tile == null ? null : CandidateGroupMapper.coordinateFromTile(tile);
        }

    private static SitePinInst resolveSeedPin(
            Design design,
            DcpAnalysisCache analysisCache,
            GroupMapping group,
            String pinName
        ) {
            if (pinName == null || pinName.isBlank()) {
                return null;
            }
            SitePinInst mapped = group.resolvedPinsByName.get(pinName);
            if (mapped != null) {
                return mapped;
            }
            String cellName = CandidateGroupMapper.cellNameFromPin(pinName);
            if (cellName == null) {
                return null;
            }
            int slashIndex = pinName.lastIndexOf('/');
            if (slashIndex <= 0 || slashIndex == pinName.length() - 1) {
                return null;
            }
            String logicalPinName = pinName.substring(slashIndex + 1);
            Cell cell = group.resolvedCellsByName.get(cellName);
            if (cell == null) {
                cell = analysisCache.cellByName(design, cellName);
            }
            if (cell == null || cell.getSiteInst() == null) {
                return null;
            }
            SitePinInst pin = CandidateGroupMapper.safeSitePinFromLogicalPin(cell, logicalPinName);
            if (pin != null) {
                return pin;
            }
            return CandidateGroupMapper.sitePinFromPhysicalMapping(cell, logicalPinName);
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
    private static ClbHeadroom computeClbHeadroom(
            Design design,
            BBox cellBbox,
            int expansionTiles
        ) {
            ClbHeadroom headroom = new ClbHeadroom();
            headroom.expansionTiles = expansionTiles;
            if (cellBbox == null || !cellBbox.hasAny()) {
                headroom.unavailableReason = "cell_bbox_unavailable";
                return headroom;
            }
            BBox expanded = cellBbox.expanded(expansionTiles);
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
                String cellName = CandidateGroupMapper.cellNameFromPin(pinName);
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
    static double maxManhattanDistance(List<Coordinate> coordinates) {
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
    static double manhattanDistance(Coordinate left, Coordinate right) {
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
    static double clamp01(double value) {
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
}
