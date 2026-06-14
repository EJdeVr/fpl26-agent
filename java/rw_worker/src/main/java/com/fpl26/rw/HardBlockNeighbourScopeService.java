package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Tile;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

final class HardBlockNeighbourScopeService {
    private static final int DEFAULT_MAX_MOVE_CELLS = 160;
    private static final int DEFAULT_MAX_RIPUP_NETS = 640;
    private static final int DEFAULT_MAX_NET_LOADS = 128;
    private static final int DEFAULT_MAX_ACCEPTED_SITES = 16;
    private static final int DEFAULT_ROUTE_HALO_TILES = 1;

    private final DcpStore dcpStore;

    HardBlockNeighbourScopeService(DcpStore dcpStore) {
        this.dcpStore = dcpStore;
    }

    String planHardBlockNeighbourScope(String paramsJson) {
        Design design = dcpStore.requireCurrentDesign();
        List<String> seedCellNames = JsonSupport.stringArrayField(paramsJson, "seed_cell_names");
        List<String> seedNetNames = JsonSupport.stringArrayField(paramsJson, "seed_net_names");
        int maxMoveCells = JsonSupport.optionalIntField(paramsJson, "max_move_cells", DEFAULT_MAX_MOVE_CELLS);
        int maxRipupNets = JsonSupport.optionalIntField(paramsJson, "max_ripup_nets", DEFAULT_MAX_RIPUP_NETS);
        int maxNetLoads = JsonSupport.optionalIntField(paramsJson, "max_net_loads", DEFAULT_MAX_NET_LOADS);
        int maxAcceptedSites = JsonSupport.optionalIntField(paramsJson, "max_accepted_sites", DEFAULT_MAX_ACCEPTED_SITES);
        int routeHaloTiles = JsonSupport.optionalIntField(paramsJson, "route_halo_tiles", DEFAULT_ROUTE_HALO_TILES);
        if (maxMoveCells < 1 || maxRipupNets < 1 || maxNetLoads < 1 || maxAcceptedSites < 1 || routeHaloTiles < 0) {
            throw new IllegalArgumentException("hardblock neighbour scope limits must be positive");
        }

        Scope scope = new Scope();
        LinkedHashSet<Net> interfaceNets = new LinkedHashSet<>();

        seedFromCells(design, seedCellNames, maxNetLoads, scope, interfaceNets);
        seedFromNets(design, seedNetNames, maxNetLoads, scope, interfaceNets);
        expandFromInterfaceNets(interfaceNets, scope);
        if (scope.hardBlockSites.isEmpty()) {
            throw new IllegalArgumentException("hardblock neighbour scope has no URAM/BRAM/DSP seed");
        }

        for (SiteInst site : scope.seedSoftSites.values()) {
            SiteIsland island = analyzeInterfaceSite(site, maxNetLoads);
            scope.candidateSiteCount++;
            if (!island.rejectionReasons.isEmpty()) {
                scope.rejectedSites.add(island);
                continue;
            }
            if (scope.acceptedSites.size() >= maxAcceptedSites) {
                island.rejectionReasons.add("accepted_site_limit");
                scope.rejectedSites.add(island);
                continue;
            }
            if (unionSize(scope.moveCells, island.moveCells) > maxMoveCells) {
                island.rejectionReasons.add("move_cell_limit");
                scope.rejectedSites.add(island);
                continue;
            }
            scope.acceptedSites.add(island);
            scope.moveCells.addAll(island.moveCells);
            scope.incidentNets.addAll(island.incidentNets);
            Tile tile = siteTile(site);
            if (tile != null) {
                scope.anchorTiles.add(new TilePoint(tile));
            }
        }

        if (scope.moveCells.isEmpty()) {
            throw new IllegalArgumentException("hardblock neighbour scope has no accepted soft-interface CLB sites");
        }
        addRouteHaloNets(design, scope.anchorTiles, routeHaloTiles, maxNetLoads, scope.routeHaloNets);
        scope.ripupNets.addAll(scope.incidentNets);
        scope.ripupNets.addAll(scope.interfaceNets);
        scope.ripupNets.addAll(cappedSet(scope.routeHaloNets, Math.max(0, maxRipupNets - scope.ripupNets.size())));
        if (scope.ripupNets.isEmpty()) {
            throw new IllegalArgumentException("hardblock neighbour scope has no signal nets to rip up");
        }

        return scope.toJson(maxMoveCells, maxRipupNets, maxNetLoads, maxAcceptedSites, routeHaloTiles);
    }

    private static void seedFromCells(
        Design design,
        List<String> seedCellNames,
        int maxNetLoads,
        Scope scope,
        LinkedHashSet<Net> interfaceNets
    ) {
        for (String cellName : seedCellNames) {
            Cell cell = resolveCell(design, cellName);
            SiteInst site = cell == null ? null : cell.getSiteInst();
            if (site == null) {
                scope.rejectedCells.add(reason(cellName, "unresolved_or_unplaced_seed_cell"));
                continue;
            }
            if (isHardBlockSite(site)) {
                scope.addHardBlockSite(site);
                interfaceNets.addAll(incidentNets(site, maxNetLoads));
            } else if (isClbSite(site)) {
                scope.seedSoftSites.putIfAbsent(siteName(site), site);
            } else {
                scope.rejectedCells.add(reason(cellName, "seed_cell_not_hardblock_or_clb"));
            }
        }
    }

    private static void seedFromNets(
        Design design,
        List<String> seedNetNames,
        int maxNetLoads,
        Scope scope,
        LinkedHashSet<Net> interfaceNets
    ) {
        for (String netName : seedNetNames) {
            Net net = resolveNet(design, netName);
            if (!safeRipupNet(net, maxNetLoads)) {
                scope.rejectedNets.add(reason(netName, "unsafe_or_unresolved_seed_net"));
                continue;
            }
            if (touchesHardBlock(net, scope)) {
                interfaceNets.add(net);
            }
        }
    }

    private static void expandFromInterfaceNets(LinkedHashSet<Net> interfaceNets, Scope scope) {
        for (Net net : interfaceNets) {
            scope.interfaceNets.add(net.getName());
            for (SitePinInst pin : safePins(net)) {
                SiteInst site = pin.getSiteInst();
                if (site == null) {
                    continue;
                }
                if (isHardBlockSite(site)) {
                    scope.addHardBlockSite(site);
                } else if (isClbSite(site)) {
                    scope.seedSoftSites.putIfAbsent(siteName(site), site);
                }
            }
        }
    }

    private static SiteIsland analyzeInterfaceSite(SiteInst site, int maxNetLoads) {
        SiteIsland island = new SiteIsland(siteName(site), siteType(site));
        for (Cell cell : safeSiteCells(site)) {
            island.allCells.add(cell.getName());
            String block = blockingCellReason(cell);
            if (!block.isEmpty()) {
                island.rejectionReasons.add(block);
                continue;
            }
            if (movableSoftInterfaceCell(cell)) {
                island.moveCells.add(cell.getName());
                if (isFfCell(cell)) {
                    island.moveFfCells.add(cell.getName());
                } else if (isLutCell(cell)) {
                    island.moveLutCells.add(cell.getName());
                }
            } else {
                island.fixedPartnerCells.add(cell.getName());
            }
        }
        if (island.moveCells.isEmpty()) {
            island.rejectionReasons.add("no_movable_lut_or_ff_cells_in_site");
        }
        for (Net net : incidentNets(site, maxNetLoads)) {
            island.incidentNets.add(net.getName());
        }
        return island;
    }

    private static void addRouteHaloNets(
        Design design,
        Set<TilePoint> anchorTiles,
        int routeHaloTiles,
        int maxNetLoads,
        Set<String> output
    ) {
        if (anchorTiles.isEmpty() || routeHaloTiles <= 0) {
            return;
        }
        for (Net net : design.getNets()) {
            if (!safeRipupNet(net, maxNetLoads) || net.getPIPs() == null) {
                continue;
            }
            for (PIP pip : net.getPIPs()) {
                Tile tile = pip == null ? null : pip.getTile();
                if (tile != null && nearAnchorTile(tile, anchorTiles, routeHaloTiles)) {
                    output.add(net.getName());
                    break;
                }
            }
        }
    }

    private static boolean touchesHardBlock(Net net, Scope scope) {
        boolean touched = false;
        for (SitePinInst pin : safePins(net)) {
            SiteInst site = pin.getSiteInst();
            if (site != null && isHardBlockSite(site)) {
                scope.addHardBlockSite(site);
                touched = true;
            }
        }
        return touched;
    }

    private static Collection<Net> incidentNets(SiteInst siteInst, int maxNetLoads) {
        LinkedHashSet<Net> result = new LinkedHashSet<>();
        for (SitePinInst pin : safeSitePins(siteInst)) {
            Net net = pin.getNet();
            if (safeRipupNet(net, maxNetLoads)) {
                result.add(net);
            }
        }
        return result;
    }

    private static String blockingCellReason(Cell cell) {
        if (cell == null || cell.getSiteInst() == null) {
            return "unplaced_cell";
        }
        String type = safeUpper(cell.getType());
        String name = safeLower(cell.getName());
        BEL bel = safeBel(cell);
        String belName = bel == null ? "" : safeUpper(bel.getName());
        if (name.contains("ila") || name.contains("debug")) {
            return "debug_or_ila_cell";
        }
        if (name.matches(".*(^|/)ram[a-h](_d1)?$")) {
            return "ram_pseudo_cell";
        }
        if (type.contains("RAM") || type.contains("SRL")) {
            return "lutram_or_srl_site";
        }
        if (type.contains("CARRY") || belName.contains("CARRY")) {
            return "carry_chain_site";
        }
        if (isHardBlockType(type) || type.contains("BUFG") || type.contains("BUFH")
            || type.contains("BUFR") || type.contains("MMCM") || type.contains("PLL")
            || type.contains("IBUF") || type.contains("OBUF") || type.contains("IOBUF")
            || type.contains("GT") || type.contains("PCIE")) {
            return "hard_or_io_cell";
        }
        if (type.contains("ROUTE") || name.contains("routethru")) {
            return "routethru_cell";
        }
        return "";
    }

    private static boolean movableSoftInterfaceCell(Cell cell) {
        if (!blockingCellReason(cell).isEmpty()) {
            return false;
        }
        return isFfCell(cell) || isLutCell(cell);
    }

    private static boolean isFfCell(Cell cell) {
        String type = safeUpper(cell.getType());
        BEL bel = safeBel(cell);
        String belName = bel == null ? "" : safeUpper(bel.getName());
        return type.startsWith("FD") || type.startsWith("LD") || belName.matches("[A-H](FF|FF2|Q|Q2).*");
    }

    private static boolean isLutCell(Cell cell) {
        String type = safeUpper(cell.getType());
        BEL bel = safeBel(cell);
        String belName = bel == null ? "" : safeUpper(bel.getName());
        return type.contains("LUT") || belName.matches("[A-H][56]?LUT");
    }

    private static boolean safeRipupNet(Net net, int maxNetLoads) {
        if (net == null || net.getName() == null || net.getName().isBlank()) {
            return false;
        }
        if (safeIsClockNet(net) || safeIsStaticNet(net)) {
            return false;
        }
        String name = safeLower(net.getName());
        if (name.contains("clk") || name.contains("clock") || name.contains("reset")
            || name.contains("rst") || name.contains("clear") || name.contains("preset")
            || name.contains("debug") || name.contains("ila") || name.contains("global_used")
            || name.equals("gnd") || name.equals("vcc") || name.contains("<const")) {
            return false;
        }
        return sinkCount(net) <= maxNetLoads;
    }

    private static Cell resolveCell(Design design, String name) {
        if (name == null || name.isBlank()) {
            return null;
        }
        try {
            return design.getCell(name);
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static Net resolveNet(Design design, String name) {
        if (name == null || name.isBlank()) {
            return null;
        }
        try {
            return design.getNet(name);
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static int sinkCount(Net net) {
        try {
            List<SitePinInst> sinkPins = net.getSinkPins();
            if (sinkPins != null) {
                return sinkPins.size();
            }
        } catch (RuntimeException ignored) {
        }
        int count = 0;
        for (SitePinInst pin : safePins(net)) {
            if (!pin.isOutPin()) {
                count++;
            }
        }
        return count;
    }

    private static List<SitePinInst> safePins(Net net) {
        try {
            List<SitePinInst> pins = net.getPins();
            return pins == null ? List.of() : pins;
        } catch (RuntimeException exc) {
            return List.of();
        }
    }

    private static Collection<SitePinInst> safeSitePins(SiteInst siteInst) {
        try {
            Collection<SitePinInst> pins = siteInst.getSitePinInsts();
            return pins == null ? List.of() : pins;
        } catch (RuntimeException exc) {
            return List.of();
        }
    }

    private static Collection<Cell> safeSiteCells(SiteInst siteInst) {
        try {
            Collection<Cell> cells = siteInst.getCells();
            return cells == null ? List.of() : cells;
        } catch (RuntimeException exc) {
            return List.of();
        }
    }

    private static BEL safeBel(Cell cell) {
        try {
            return cell.getBEL();
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static boolean safeIsClockNet(Net net) {
        try {
            return net.isClockNet();
        } catch (RuntimeException exc) {
            return false;
        }
    }

    private static boolean safeIsStaticNet(Net net) {
        try {
            return net.isStaticNet();
        } catch (RuntimeException exc) {
            return false;
        }
    }

    private static boolean isClbSite(SiteInst siteInst) {
        return siteType(siteInst).contains("SLICE");
    }

    private static boolean isHardBlockSite(SiteInst siteInst) {
        return isHardBlockType(siteType(siteInst));
    }

    private static boolean isHardBlockType(String type) {
        String upper = safeUpper(type);
        return upper.contains("URAM") || upper.contains("RAMB") || upper.contains("DSP");
    }

    private static String siteName(SiteInst siteInst) {
        try {
            if (siteInst.getSite() != null) {
                return siteInst.getSite().getName();
            }
        } catch (RuntimeException ignored) {
        }
        return siteInst.getName();
    }

    private static String siteType(SiteInst siteInst) {
        try {
            if (siteInst.getSiteTypeEnum() != null) {
                return safeUpper(siteInst.getSiteTypeEnum().name());
            }
        } catch (RuntimeException ignored) {
        }
        return "";
    }

    private static Tile siteTile(SiteInst siteInst) {
        try {
            return siteInst.getTile();
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static boolean nearAnchorTile(Tile tile, Set<TilePoint> anchors, int routeHaloTiles) {
        TilePoint point = new TilePoint(tile);
        for (TilePoint anchor : anchors) {
            if (Math.abs(point.column - anchor.column) <= routeHaloTiles
                && Math.abs(point.row - anchor.row) <= routeHaloTiles) {
                return true;
            }
        }
        return false;
    }

    private static int unionSize(Set<String> first, Set<String> second) {
        LinkedHashSet<String> union = new LinkedHashSet<>(first);
        union.addAll(second);
        return union.size();
    }

    private static Set<String> cappedSet(Set<String> values, int limit) {
        LinkedHashSet<String> result = new LinkedHashSet<>();
        if (limit <= 0) {
            return result;
        }
        for (String value : values) {
            if (value == null || value.isBlank()) {
                continue;
            }
            result.add(value);
            if (result.size() >= limit) {
                break;
            }
        }
        return result;
    }

    private static String reason(String objectName, String reason) {
        return (objectName == null || objectName.isBlank() ? "<unknown>" : objectName) + "::" + reason;
    }

    private static String jsonArray(Collection<String> values) {
        StringBuilder builder = new StringBuilder("[");
        boolean first = true;
        for (String value : values) {
            if (value == null || value.isBlank()) {
                continue;
            }
            if (!first) {
                builder.append(',');
            }
            builder.append('"').append(JsonSupport.escape(value)).append('"');
            first = false;
        }
        builder.append(']');
        return builder.toString();
    }

    private static String jsonSiteArray(Collection<SiteIsland> sites) {
        StringBuilder builder = new StringBuilder("[");
        boolean first = true;
        for (SiteIsland site : sites) {
            if (!first) {
                builder.append(',');
            }
            builder.append('{')
                .append("\"site\":\"").append(JsonSupport.escape(site.siteName)).append('"')
                .append(",\"site_type\":\"").append(JsonSupport.escape(site.siteType)).append('"')
                .append(",\"move_cells\":").append(jsonArray(site.moveCells))
                .append(",\"move_lut_cells\":").append(jsonArray(site.moveLutCells))
                .append(",\"move_ff_cells\":").append(jsonArray(site.moveFfCells))
                .append(",\"fixed_partner_cells\":").append(jsonArray(site.fixedPartnerCells))
                .append(",\"all_cells\":").append(jsonArray(site.allCells))
                .append(",\"incident_nets\":").append(jsonArray(site.incidentNets))
                .append(",\"rejection_reasons\":").append(jsonArray(site.rejectionReasons))
                .append('}');
            first = false;
        }
        builder.append(']');
        return builder.toString();
    }

    private static String safeUpper(String value) {
        return value == null ? "" : value.toUpperCase(Locale.ROOT);
    }

    private static String safeLower(String value) {
        return value == null ? "" : value.toLowerCase(Locale.ROOT);
    }

    private static final class Scope {
        final LinkedHashSet<String> hardBlockSites = new LinkedHashSet<>();
        final LinkedHashMap<String, SiteInst> seedSoftSites = new LinkedHashMap<>();
        final LinkedHashSet<String> moveCells = new LinkedHashSet<>();
        final LinkedHashSet<String> ripupNets = new LinkedHashSet<>();
        final LinkedHashSet<String> incidentNets = new LinkedHashSet<>();
        final LinkedHashSet<String> interfaceNets = new LinkedHashSet<>();
        final LinkedHashSet<String> routeHaloNets = new LinkedHashSet<>();
        final LinkedHashSet<String> rejectedCells = new LinkedHashSet<>();
        final LinkedHashSet<String> rejectedNets = new LinkedHashSet<>();
        final LinkedHashSet<TilePoint> anchorTiles = new LinkedHashSet<>();
        final List<SiteIsland> acceptedSites = new ArrayList<>();
        final List<SiteIsland> rejectedSites = new ArrayList<>();
        int candidateSiteCount = 0;

        void addHardBlockSite(SiteInst site) {
            hardBlockSites.add(siteName(site));
            Tile tile = siteTile(site);
            if (tile != null) {
                anchorTiles.add(new TilePoint(tile));
            }
        }

        int movedLutCount() {
            int count = 0;
            for (SiteIsland site : acceptedSites) {
                count += site.moveLutCells.size();
            }
            return count;
        }

        int movedFfCount() {
            int count = 0;
            for (SiteIsland site : acceptedSites) {
                count += site.moveFfCells.size();
            }
            return count;
        }

        String toJson(int maxMoveCells, int maxRipupNets, int maxNetLoads, int maxAcceptedSites, int routeHaloTiles) {
            List<String> move = new ArrayList<>(cappedSet(moveCells, maxMoveCells));
            List<String> ripup = new ArrayList<>(cappedSet(ripupNets, maxRipupNets));
            return "\"status\":\"ok\""
                + ",\"schema_version\":1"
                + ",\"scope_source\":\"hard_block_neighbour_repair_v1\""
                + ",\"hard_block_sites\":" + jsonArray(hardBlockSites)
                + ",\"move_cells\":" + jsonArray(move)
                + ",\"ripup_nets\":" + jsonArray(ripup)
                + ",\"accepted_sites\":" + jsonSiteArray(acceptedSites)
                + ",\"rejected_sites\":" + jsonSiteArray(rejectedSites)
                + ",\"interface_nets\":" + jsonArray(interfaceNets)
                + ",\"incident_nets\":" + jsonArray(incidentNets)
                + ",\"route_halo_nets\":" + jsonArray(routeHaloNets)
                + ",\"rejected_cells\":" + jsonArray(rejectedCells)
                + ",\"rejected_nets\":" + jsonArray(rejectedNets)
                + ",\"counts\":{"
                + "\"hard_block_sites\":" + hardBlockSites.size()
                + ",\"candidate_sites\":" + candidateSiteCount
                + ",\"accepted_sites\":" + acceptedSites.size()
                + ",\"rejected_sites\":" + rejectedSites.size()
                + ",\"move_cells\":" + move.size()
                + ",\"move_lut_cells\":" + movedLutCount()
                + ",\"move_ff_cells\":" + movedFfCount()
                + ",\"ripup_nets\":" + ripup.size()
                + ",\"interface_nets\":" + interfaceNets.size()
                + ",\"incident_nets\":" + incidentNets.size()
                + ",\"route_halo_nets\":" + routeHaloNets.size()
                + ",\"rejected_cells\":" + rejectedCells.size()
                + ",\"rejected_nets\":" + rejectedNets.size()
                + "}"
                + ",\"limits\":{"
                + "\"max_move_cells\":" + maxMoveCells
                + ",\"max_ripup_nets\":" + maxRipupNets
                + ",\"max_net_loads\":" + maxNetLoads
                + ",\"max_accepted_sites\":" + maxAcceptedSites
                + ",\"route_halo_tiles\":" + routeHaloTiles
                + "}";
        }
    }

    private static final class SiteIsland {
        final String siteName;
        final String siteType;
        final LinkedHashSet<String> moveCells = new LinkedHashSet<>();
        final LinkedHashSet<String> moveLutCells = new LinkedHashSet<>();
        final LinkedHashSet<String> moveFfCells = new LinkedHashSet<>();
        final LinkedHashSet<String> fixedPartnerCells = new LinkedHashSet<>();
        final LinkedHashSet<String> allCells = new LinkedHashSet<>();
        final LinkedHashSet<String> incidentNets = new LinkedHashSet<>();
        final LinkedHashSet<String> rejectionReasons = new LinkedHashSet<>();

        SiteIsland(String siteName, String siteType) {
            this.siteName = siteName;
            this.siteType = siteType;
        }
    }

    private static final class TilePoint {
        final int column;
        final int row;

        TilePoint(Tile tile) {
            this.column = tile.getColumn();
            this.row = tile.getRow();
        }

        @Override
        public boolean equals(Object other) {
            if (!(other instanceof TilePoint point)) {
                return false;
            }
            return column == point.column && row == point.row;
        }

        @Override
        public int hashCode() {
            return 31 * column + row;
        }
    }
}
