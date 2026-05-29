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
final class RoutePressureService {
    private final Map<RoutePressureCacheKey, RoutePressureSummary> routePressureCache =
        new HashMap<>();
    RoutePressureSummary forCheckpoint(
            Design design,
            Path checkpointPath,
            long byteCount,
            String sha256,
            EnrichmentOptions options
        ) {
            RoutePressureCacheKey key = new RoutePressureCacheKey(
                checkpointPath.toAbsolutePath().normalize().toString(),
                byteCount,
                sha256.toLowerCase(Locale.ROOT),
                options.routePressureWindowWidth,
                options.routePressureWindowHeight,
                options.maxRoutePressureRegions,
                ROUTE_PRESSURE_MODE,
                "full_design"
            );
            RoutePressureSummary cached = routePressureCache.get(key);
            if (cached != null) {
                return cached.copyForCacheHit();
            }
            RoutePressureSummary computed = computeRoutePressure(design, options);
            computed.cacheKey = key;
            computed.cacheStatus = "computed";
            computed.cacheLookupStatus = "miss";
            computed.cacheReused = false;
            computed.scope = ROUTE_PRESSURE_SCOPE;
            computed.mode = ROUTE_PRESSURE_MODE;
            computed.status = computed.computed ? "computed" : "unavailable";
            routePressureCache.put(key, computed.copyForCacheStorage());
            return computed;
        }

    RoutePressureSummary forRegion(
            Design design,
            Path checkpointPath,
            long byteCount,
            String sha256,
            EnrichmentOptions options,
            BBox regionBBox,
            String groupId,
            int expansionTiles
        ) {
            if (regionBBox == null || !regionBBox.hasAny()) {
                throw new IllegalArgumentException("path_group_region bbox must be non-empty");
            }
            if (groupId == null || groupId.isBlank()) {
                throw new IllegalArgumentException("path_group_region group_id must be non-empty");
            }
            if (expansionTiles < 0) {
                throw new IllegalArgumentException("path_group_region expansion_tiles must be non-negative");
            }
            BBox expandedBBox = regionBBox.expanded(expansionTiles);
            String scopeKey = "group=" + groupId
                + ";bbox=" + bboxKey(regionBBox)
                + ";expanded=" + bboxKey(expandedBBox)
                + ";expansion=" + expansionTiles;
            RoutePressureCacheKey key = new RoutePressureCacheKey(
                checkpointPath.toAbsolutePath().normalize().toString(),
                byteCount,
                sha256.toLowerCase(Locale.ROOT),
                options.routePressureWindowWidth,
                options.routePressureWindowHeight,
                options.maxRoutePressureRegions,
                ROUTE_PRESSURE_MODE_PATH_GROUP,
                scopeKey
            );
            RoutePressureSummary cached = routePressureCache.get(key);
            if (cached != null) {
                return cached.copyForCacheHit();
            }
            RoutePressureSummary computed = computeRoutePressure(design, options, expandedBBox);
            computed.cacheKey = key;
            computed.cacheStatus = "computed";
            computed.cacheLookupStatus = "miss";
            computed.cacheReused = false;
            computed.scope = ROUTE_PRESSURE_SCOPE_PATH_GROUP;
            computed.mode = ROUTE_PRESSURE_MODE_PATH_GROUP;
            computed.status = computed.computed ? "computed" : "unavailable";
            computed.groupId = groupId;
            computed.regionBBox = regionBBox;
            computed.expandedBBox = expandedBBox;
            computed.expansionTiles = expansionTiles;
            routePressureCache.put(key, computed.copyForCacheStorage());
            return computed;
        }

    private static RoutePressureSummary computeRoutePressure(
            Design design,
            EnrichmentOptions options
        ) {
            return computeRoutePressure(design, options, null);
        }

    private static RoutePressureSummary computeRoutePressure(
            Design design,
            EnrichmentOptions options,
            BBox pipFilter
        ) {
            RoutePressureSummary summary = new RoutePressureSummary();
            summary.windowWidth = options.routePressureWindowWidth;
            summary.windowHeight = options.routePressureWindowHeight;
            summary.maxRegions = options.maxRoutePressureRegions;
            Map<WindowKey, PressureWindowAccumulator> windows = new HashMap<>();
            for (Net net : design.getNets()) {
                if (net == null) {
                    continue;
                }
                summary.totalNetsVisited++;
                String netName = net.getName();
                if (netName == null || netName.isBlank()) {
                    netName = "<unnamed_net_" + summary.totalNetsVisited + ">";
                }
                List<PIP> pips = net.getPIPs();
                if (pips == null || pips.isEmpty()) {
                    continue;
                }
                summary.routedNetsWithPips++;
                for (PIP pip : pips) {
                    if (pip == null) {
                        continue;
                    }
                    Tile tile = pip.getTile();
                    if (tile == null) {
                        summary.skippedPipsWithoutTile++;
                        continue;
                    }
                    if (pipFilter != null && !pipFilter.contains(tile)) {
                        continue;
                    }
                    summary.routedPipsConsidered++;
                    int x = tile.getColumn();
                    int y = tile.getRow();
                    int minWindowX = Math.max(0, x - options.routePressureWindowWidth + 1);
                    int minWindowY = Math.max(0, y - options.routePressureWindowHeight + 1);
                    for (int xmin = minWindowX; xmin <= x; xmin++) {
                        for (int ymin = minWindowY; ymin <= y; ymin++) {
                            WindowKey key = new WindowKey(xmin, ymin);
                            PressureWindowAccumulator accumulator = windows.get(key);
                            if (accumulator == null) {
                                accumulator = new PressureWindowAccumulator(key);
                                windows.put(key, accumulator);
                            }
                            accumulator.usedPips++;
                            accumulator.netNames.add(netName);
                        }
                    }
                }
            }
            summary.candidateWindowCount = windows.size();
            if (summary.routedPipsConsidered <= 0) {
                summary.computed = false;
                summary.reason =
                    summary.skippedPipsWithoutTile > 0
                        ? "tile_coordinates_unavailable"
                        : "no_routed_pips";
                return summary;
            }
            summary.computed = true;
            List<PressureWindowAccumulator> accumulators = new ArrayList<>(windows.values());
            accumulators.sort(
                Comparator.comparingInt((PressureWindowAccumulator accumulator) -> accumulator.usedPips)
                    .reversed()
                    .thenComparing(
                        Comparator.comparingInt(
                            (PressureWindowAccumulator accumulator) -> accumulator.netNames.size()
                        ).reversed()
                    )
                    .thenComparingInt(accumulator -> accumulator.key.xmin)
                    .thenComparingInt(accumulator -> accumulator.key.ymin)
            );
            int limit = Math.min(options.maxRoutePressureRegions, accumulators.size());
            for (int index = 0; index < limit; index++) {
                PressureWindowAccumulator accumulator = accumulators.get(index);
                BBox bbox = new BBox();
                bbox.include(accumulator.key.xmin, accumulator.key.ymin);
                bbox.include(
                    accumulator.key.xmin + options.routePressureWindowWidth - 1,
                    accumulator.key.ymin + options.routePressureWindowHeight - 1
                );
                summary.topRegions.add(
                    new PressureRegion(
                        "rw_pressure_" + index,
                        bbox,
                        accumulator.usedPips,
                        accumulator.netNames.size()
                    )
                );
            }
            return summary;
        }

    private static String bboxKey(BBox bbox) {
        return bbox.xmin + ":" + bbox.xmax + ":" + bbox.ymin + ":" + bbox.ymax;
    }
}
