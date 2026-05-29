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
final class CandidateGroupMapper {
    List<GroupMapping> mapGroups(
        Design design,
        DcpAnalysisCache analysisCache,
        List<GroupInput> inputs
    ) {
        List<GroupMapping> groups = new ArrayList<>();
        for (GroupInput input : inputs) {
            groups.add(mapGroup(design, analysisCache, input));
        }
        return groups;
    }
    Summary summarize(List<GroupMapping> groups) {
        return summarizeGroups(groups);
    }
    private static GroupMapping mapGroup(
        Design design,
        DcpAnalysisCache analysisCache,
        GroupInput input
    ) {
            GroupMapping result = new GroupMapping(input);
            for (String cellName : uniqueOrdered(input.orderedCells)) {
                Cell cell = analysisCache.cellByName(design, cellName);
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
                Net net = analysisCache.netByName(design, netName);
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
                PinResolution resolution = resolvePin(design, analysisCache, pinName);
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
    private static PinResolution resolvePin(
        Design design,
        DcpAnalysisCache analysisCache,
        String pinName
    ) {
            if (pinName == null || pinName.isBlank()) {
                return new PinResolution(null, "pin_name_empty");
            }
            int slashIndex = pinName.lastIndexOf('/');
            if (slashIndex <= 0 || slashIndex == pinName.length() - 1) {
                return new PinResolution(null, "top_level_or_pseudo_pin");
            }
            String cellName = pinName.substring(0, slashIndex);
            String logicalPinName = pinName.substring(slashIndex + 1);
            Cell cell = analysisCache.cellByName(design, cellName);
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
    static SitePinInst safeSitePinFromLogicalPin(Cell cell, String logicalPinName) {
            try {
                return cell.getSitePinFromLogicalPin(logicalPinName, Collections.emptyList());
            } catch (RuntimeException ignored) {
                return null;
            }
        }
    static SitePinInst sitePinFromPhysicalMapping(Cell cell, String logicalPinName) {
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
    static String tileKey(Tile tile) {
            return tile.getName() == null ? "<no-tile>" : tile.getName();
        }
    static String pipKey(PIP pip) {
            Tile tile = pip.getTile();
            String tileName = tile == null ? "<no-tile>" : tile.getName();
            return tileName + ":" + pip.getStartWireIndex() + "->" + pip.getEndWireIndex();
        }
    static Coordinate coordinateFromSitePin(SitePinInst pin) {
            Tile tile = pin.getTile();
            return tile == null ? null : coordinateFromTile(tile);
        }
    static Coordinate coordinateFromTile(Tile tile) {
            return new Coordinate(tile.getColumn(), tile.getRow());
        }
    static List<String> endpointPinNames(GroupInput input) {
            List<String> values = new ArrayList<>();
            values.add(input.firstDataSourcePin);
            values.addAll(input.timingEndpointPins);
            values.addAll(input.captureDataPins);
            return uniqueOrdered(values);
        }
    static List<String> captureEndpointPinNames(GroupInput input) {
            List<String> values = new ArrayList<>();
            values.addAll(input.timingEndpointPins);
            values.addAll(input.captureDataPins);
            return uniqueOrdered(values);
        }
    static Set<String> endpointCellNames(GroupInput input) {
            Set<String> result = new LinkedHashSet<>();
            for (String pinName : endpointPinNames(input)) {
                String cellName = cellNameFromPin(pinName);
                if (cellName != null && !cellName.isBlank()) {
                    result.add(cellName);
                }
            }
            return result;
        }
    static String cellNameFromPin(String pinName) {
            if (pinName == null) {
                return null;
            }
            int slashIndex = pinName.lastIndexOf('/');
            if (slashIndex <= 0) {
                return null;
            }
            return pinName.substring(0, slashIndex);
        }
    private static Summary summarizeGroups(List<GroupMapping> groups) {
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
    static List<String> uniqueOrdered(List<String> values) {
            LinkedHashSet<String> unique = new LinkedHashSet<>();
            for (String value : values) {
                if (value != null && !value.isBlank()) {
                    unique.add(value);
                }
            }
            return new ArrayList<>(unique);
        }
    static List<String> sortedList(Set<String> values) {
            List<String> result = new ArrayList<>(values);
            Collections.sort(result);
            return result;
        }
    static Map<String, Coordinate> sortedCoordinateMap(
            Map<String, Coordinate> coordinatesByKey
        ) {
            List<String> keys = new ArrayList<>(coordinatesByKey.keySet());
            Collections.sort(keys);
            Map<String, Coordinate> result = new LinkedHashMap<>();
            for (String key : keys) {
                result.put(key, coordinatesByKey.get(key));
            }
            return result;
        }
}
