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
import java.util.Map;
import java.util.Set;

final class LocalReplaceScopeService {
    private static final String CELL_SCOPE_COMB_ONLY = "comb_only";
    private static final String CELL_SCOPE_COMB_PLUS_LOCAL_FFS = "comb_plus_local_ffs";
    private static final int DEFAULT_MAX_MOVE_CELLS = 24;
    private static final int DEFAULT_MAX_RIPUP_NETS = 96;
    private static final int DEFAULT_MAX_NET_LOADS = 64;
    private static final int DEFAULT_ROUTE_HALO_TILES = 1;
    private static final int DEFAULT_MAX_ACCEPTED_SITES = 4;

    private final DcpStore dcpStore;

    LocalReplaceScopeService(DcpStore dcpStore) {
        this.dcpStore = dcpStore;
    }

    String planLocalReplaceScope(String paramsJson) {
        Design design = dcpStore.requireCurrentDesign();
        List<String> seedCellNames = JsonSupport.stringArrayField(paramsJson, "seed_cell_names");
        List<String> seedNetNames = JsonSupport.stringArrayField(paramsJson, "seed_net_names");
        int maxMoveCells = JsonSupport.optionalIntField(paramsJson, "max_move_cells", DEFAULT_MAX_MOVE_CELLS);
        int maxRipupNets = JsonSupport.optionalIntField(paramsJson, "max_ripup_nets", DEFAULT_MAX_RIPUP_NETS);
        int maxNetLoads = JsonSupport.optionalIntField(paramsJson, "max_net_loads", DEFAULT_MAX_NET_LOADS);
        int routeHaloTiles = JsonSupport.optionalIntField(paramsJson, "route_halo_tiles", DEFAULT_ROUTE_HALO_TILES);
        int maxAcceptedSites = JsonSupport.optionalIntField(paramsJson, "max_accepted_sites", DEFAULT_MAX_ACCEPTED_SITES);
        String cellScope = JsonSupport.optionalStringField(paramsJson, "cell_scope");
        if (cellScope.isEmpty()) {
            cellScope = CELL_SCOPE_COMB_ONLY;
        }
        if (!CELL_SCOPE_COMB_ONLY.equals(cellScope) && !CELL_SCOPE_COMB_PLUS_LOCAL_FFS.equals(cellScope)) {
            throw new IllegalArgumentException("unsupported local replace cell_scope: " + cellScope);
        }
        if (maxMoveCells < 1 || maxRipupNets < 1 || maxNetLoads < 1 || routeHaloTiles < 0 || maxAcceptedSites < 1) {
            throw new IllegalArgumentException("local replace scope limits must be positive");
        }

        Scope scope = new Scope();
        LinkedHashMap<String, SiteInst> candidateSites = seedCandidateSites(design, seedCellNames, seedNetNames, maxNetLoads, scope);
        for (SiteInst siteInst : candidateSites.values()) {
            SiteIsland island = analyzeSiteIsland(siteInst, maxNetLoads, cellScope);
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
            if (unionSize(scope.incidentNets, island.incidentNets) > maxRipupNets) {
                island.rejectionReasons.add("incident_net_limit");
                scope.rejectedSites.add(island);
                continue;
            }
            scope.acceptedSites.add(island);
            scope.moveCells.addAll(island.moveCells);
            scope.incidentNets.addAll(island.incidentNets);
            Tile tile = siteTile(siteInst);
            if (tile != null) {
                scope.acceptedTiles.add(new TilePoint(tile));
            }
        }

        addAdjacentRouteHaloNets(design, scope.acceptedTiles, routeHaloTiles, maxNetLoads, scope.routeHaloNets);
        scope.ripupNets.addAll(scope.incidentNets);
        scope.ripupNets.addAll(cappedSet(scope.routeHaloNets, Math.max(0, maxRipupNets - scope.ripupNets.size())));

        if (scope.moveCells.isEmpty()) {
            throw new IllegalArgumentException("local replace scope has no accepted CLB site islands");
        }
        if (scope.ripupNets.isEmpty()) {
            throw new IllegalArgumentException("local replace scope has no signal nets to rip up");
        }

        List<String> moveCells = capped(scope.moveCells, maxMoveCells);
        List<String> ripupNets = capped(scope.ripupNets, maxRipupNets);
        return "\"status\":\"ok\""
            + ",\"schema_version\":3"
            + ",\"scope_source\":\"feature_extraction_plus_cached_rapidwright_clb_site_islands_v2\""
            + ",\"cell_scope\":\"" + JsonSupport.escape(cellScope) + "\""
            + ",\"move_cells\":" + jsonArray(moveCells)
            + ",\"ripup_nets\":" + jsonArray(ripupNets)
            + ",\"accepted_sites\":" + jsonSiteArray(scope.acceptedSites)
            + ",\"rejected_sites\":" + jsonSiteArray(scope.rejectedSites)
            + ",\"incident_nets\":" + jsonArray(scope.incidentNets)
            + ",\"route_halo_nets\":" + jsonArray(scope.routeHaloNets)
            + ",\"rejected_cells\":" + jsonArray(scope.rejectedCells)
            + ",\"rejected_nets\":" + jsonArray(scope.rejectedNets)
            + ",\"closure_stats\":{"
            + "\"candidate_sites\":" + scope.candidateSiteCount
            + ",\"accepted_sites\":" + scope.acceptedSites.size()
            + ",\"rejected_sites\":" + scope.rejectedSites.size()
            + ",\"move_cells\":" + moveCells.size()
            + ",\"move_lut_cells\":" + scope.movedLutCount()
            + ",\"move_ff_cells\":" + scope.movedFfCount()
            + ",\"incident_nets\":" + scope.incidentNets.size()
            + ",\"route_halo_nets\":" + scope.routeHaloNets.size()
            + ",\"ripup_nets\":" + ripupNets.size()
            + "}"
            + ",\"limits\":{"
            + "\"max_move_cells\":" + maxMoveCells
            + ",\"cell_scope\":\"" + JsonSupport.escape(cellScope) + "\""
            + ",\"max_ripup_nets\":" + maxRipupNets
            + ",\"max_net_loads\":" + maxNetLoads
            + ",\"route_halo_tiles\":" + routeHaloTiles
            + ",\"max_accepted_sites\":" + maxAcceptedSites
            + "}"
            + ",\"counts\":{"
            + "\"move_cells\":" + moveCells.size()
            + ",\"move_lut_cells\":" + scope.movedLutCount()
            + ",\"move_ff_cells\":" + scope.movedFfCount()
            + ",\"ripup_nets\":" + ripupNets.size()
            + ",\"accepted_sites\":" + scope.acceptedSites.size()
            + ",\"rejected_sites\":" + scope.rejectedSites.size()
            + ",\"incident_nets\":" + scope.incidentNets.size()
            + ",\"route_halo_nets\":" + scope.routeHaloNets.size()
            + ",\"rejected_cells\":" + scope.rejectedCells.size()
            + ",\"rejected_nets\":" + scope.rejectedNets.size()
            + "}";
    }

    private static LinkedHashMap<String, SiteInst> seedCandidateSites(
        Design design,
        List<String> seedCellNames,
        List<String> seedNetNames,
        int maxNetLoads,
        Scope scope
    ) {
        LinkedHashMap<String, SiteInst> candidateSites = new LinkedHashMap<>();
        for (String cellName : seedCellNames) {
            Cell cell = resolveCell(design, cellName);
            SiteInst siteInst = cell == null ? null : cell.getSiteInst();
            if (siteInst == null) {
                scope.rejectedCells.add(reason(cellName, "unresolved_or_unplaced_cell"));
                continue;
            }
            if (isClbSite(siteInst)) {
                candidateSites.putIfAbsent(siteName(siteInst), siteInst);
            } else {
                scope.rejectedCells.add(reason(cellName, "non_clb_site"));
            }
        }
        for (String netName : seedNetNames) {
            Net net = resolveNet(design, netName);
            if (!safeRipupNet(net, maxNetLoads)) {
                scope.rejectedNets.add(reason(netName, "unsafe_or_unresolved_seed_net"));
                continue;
            }
            for (SitePinInst pin : safePins(net)) {
                SiteInst siteInst = pin.getSiteInst();
                if (siteInst != null && isClbSite(siteInst)) {
                    candidateSites.putIfAbsent(siteName(siteInst), siteInst);
                }
            }
        }
        return candidateSites;
    }

    private static SiteIsland analyzeSiteIsland(SiteInst siteInst, int maxNetLoads, String cellScope) {
        SiteIsland island = new SiteIsland(siteName(siteInst), siteType(siteInst));
        if (!isClbSite(siteInst)) {
            island.rejectionReasons.add("non_clb_site");
            return island;
        }
        for (Cell cell : safeSiteCells(siteInst)) {
            island.allCells.add(cell.getName());
            String reason = blockingSiteReason(cell);
            if (!reason.isEmpty()) {
                island.rejectionReasons.add(reason);
                continue;
            }
            if (movableCellForScope(cell, cellScope)) {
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
            island.rejectionReasons.add("no_movable_cells_in_site");
        }
        for (Net net : incidentNets(siteInst, maxNetLoads)) {
            island.incidentNets.add(net.getName());
            if (touchesHardBlock(net)) {
                island.rejectionReasons.add("hard_block_adjacency");
            }
        }
        return island;
    }

    private static void addAdjacentRouteHaloNets(
        Design design,
        Set<TilePoint> acceptedTiles,
        int routeHaloTiles,
        int maxNetLoads,
        Set<String> output
    ) {
        if (acceptedTiles.isEmpty() || routeHaloTiles <= 0) {
            return;
        }
        for (Net net : design.getNets()) {
            if (!safeRipupNet(net, maxNetLoads) || net.getPIPs() == null) {
                continue;
            }
            for (PIP pip : net.getPIPs()) {
                Tile tile = pip == null ? null : pip.getTile();
                if (tile != null && nearAcceptedTile(tile, acceptedTiles, routeHaloTiles)) {
                    output.add(net.getName());
                    break;
                }
            }
        }
    }

    private static boolean nearAcceptedTile(Tile tile, Set<TilePoint> acceptedTiles, int routeHaloTiles) {
        TilePoint point = new TilePoint(tile);
        for (TilePoint accepted : acceptedTiles) {
            if (Math.abs(point.column - accepted.column) <= routeHaloTiles
                && Math.abs(point.row - accepted.row) <= routeHaloTiles) {
                return true;
            }
        }
        return false;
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

    private static String blockingSiteReason(Cell cell) {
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
        if (type.contains("DSP")
            || type.contains("RAMB")
            || type.contains("URAM")
            || type.contains("BUFG")
            || type.contains("BUFH")
            || type.contains("BUFR")
            || type.contains("MMCM")
            || type.contains("PLL")
            || type.contains("IBUF")
            || type.contains("OBUF")
            || type.contains("IOBUF")
            || type.contains("GT")
            || type.contains("PCIE")) {
            return "hard_or_io_cell";
        }
        if (type.contains("ROUTE") || name.contains("routethru")) {
            return "routethru_cell";
        }
        return "";
    }

    private static boolean movableCellForScope(Cell cell, String cellScope) {
        if (!blockingSiteReason(cell).isEmpty()) {
            return false;
        }
        if (CELL_SCOPE_COMB_PLUS_LOCAL_FFS.equals(cellScope) && isFfCell(cell)) {
            return true;
        }
        return movableCombinationalCell(cell);
    }

    private static boolean movableCombinationalCell(Cell cell) {
        String type = safeUpper(cell.getType());
        BEL bel = safeBel(cell);
        String belName = bel == null ? "" : safeUpper(bel.getName());
        if (type.startsWith("FD") || type.startsWith("LD") || belName.matches("[A-H](FF|FF2|Q|Q2).*")) {
            return false;
        }
        return blockingSiteReason(cell).isEmpty();
    }

    private static boolean isFfCell(Cell cell) {
        String type = safeUpper(cell.getType());
        BEL bel = safeBel(cell);
        String belName = bel == null ? "" : safeUpper(bel.getName());
        return type.startsWith("FD") || belName.matches("[A-H](FF|FF2|Q|Q2).*");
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
        if (name.contains("clk")
            || name.contains("clock")
            || name.contains("reset")
            || name.contains("rst")
            || name.contains("clear")
            || name.contains("preset")
            || name.contains("debug")
            || name.contains("ila")
            || name.contains("global_used")
            || name.equals("gnd")
            || name.equals("vcc")
            || name.contains("<const")) {
            return false;
        }
        return sinkCount(net) <= maxNetLoads;
    }

    private static boolean touchesHardBlock(Net net) {
        for (SitePinInst pin : safePins(net)) {
            SiteInst siteInst = pin.getSiteInst();
            String type = siteInst == null ? "" : siteType(siteInst);
            if (type.contains("DSP") || type.contains("RAMB") || type.contains("URAM")) {
                return true;
            }
        }
        return false;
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

    private static boolean isClbSite(SiteInst siteInst) {
        String type = siteType(siteInst);
        return type.contains("SLICE");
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

    private static int unionSize(Set<String> first, Set<String> second) {
        LinkedHashSet<String> union = new LinkedHashSet<>(first);
        union.addAll(second);
        return union.size();
    }

    private static List<String> capped(Set<String> values, int limit) {
        return new ArrayList<>(cappedSet(values, limit));
    }

    private static String reason(String objectName, String reason) {
        return (objectName == null || objectName.isBlank() ? "<unknown>" : objectName) + "::" + reason;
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

    private static String safeUpper(String value) {
        return value == null ? "" : value.toUpperCase(Locale.ROOT);
    }

    private static String safeLower(String value) {
        return value == null ? "" : value.toLowerCase(Locale.ROOT);
    }

    private static final class Scope {
        final LinkedHashSet<String> moveCells = new LinkedHashSet<>();
        final LinkedHashSet<String> ripupNets = new LinkedHashSet<>();
        final LinkedHashSet<String> incidentNets = new LinkedHashSet<>();
        final LinkedHashSet<String> routeHaloNets = new LinkedHashSet<>();
        final LinkedHashSet<String> rejectedCells = new LinkedHashSet<>();
        final LinkedHashSet<String> rejectedNets = new LinkedHashSet<>();
        final LinkedHashSet<TilePoint> acceptedTiles = new LinkedHashSet<>();
        final List<SiteIsland> acceptedSites = new ArrayList<>();
        final List<SiteIsland> rejectedSites = new ArrayList<>();
        int candidateSiteCount = 0;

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
            if (!(other instanceof TilePoint)) {
                return false;
            }
            TilePoint point = (TilePoint) other;
            return column == point.column && row == point.row;
        }

        @Override
        public int hashCode() {
            return 31 * column + row;
        }
    }
}
