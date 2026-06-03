package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Tile;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

final class RoutePressureService {
    RoutePressureSummary forRegion(
            Design design,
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
            BBox routeUtilizationBBox = expandedAndClamped(regionBBox, expansionTiles);
            return computeRoutePressure(design, options, routeUtilizationBBox, groupId);
        }

    private static RoutePressureSummary computeRoutePressure(
            Design design,
            EnrichmentOptions options,
            BBox routeUtilizationBBox,
            String groupId
        ) {
            RoutePressureSummary summary = new RoutePressureSummary();
            summary.groupId = groupId;
            summary.routeUtilizationBBox = routeUtilizationBBox.copy();
            summary.windowWidth = options.routePressureWindowWidth;
            summary.windowHeight = options.routePressureWindowHeight;

            Map<WindowKey, PressureWindowAccumulator> windows = buildWindows(
                routeUtilizationBBox,
                options.routePressureWindowWidth,
                options.routePressureWindowHeight
            );
            summary.windowCount = windows.size();
            countAvailablePips(design, routeUtilizationBBox, windows, options, summary);

            Set<String> uniqueRoutedNetNames = new HashSet<>();
            for (Net net : design.getNets()) {
                if (net == null) {
                    continue;
                }
                String netName = net.getName();
                if (netName == null || netName.isBlank()) {
                    netName = "<unnamed_net>";
                }
                List<PIP> pips = net.getPIPs();
                if (pips == null || pips.isEmpty()) {
                    continue;
                }
                boolean netTouchesBBox = false;
                for (PIP pip : pips) {
                    if (pip == null) {
                        continue;
                    }
                    Tile tile = pip.getTile();
                    if (tile == null || !routeUtilizationBBox.contains(tile)) {
                        continue;
                    }
                    summary.usedPipCount++;
                    netTouchesBBox = true;
                    incrementUsedWindowsContainingTile(tile, windows, routeUtilizationBBox, options);
                }
                if (netTouchesBBox) {
                    uniqueRoutedNetNames.add(netName);
                }
            }

            summary.uniqueRoutedNetCount = uniqueRoutedNetNames.size();
            summary.usedPipFraction = fraction(summary.usedPipCount, summary.availablePipCount);
            List<Double> windowFractions = new ArrayList<>();
            for (PressureWindowAccumulator window : windows.values()) {
                windowFractions.add(fraction(window.usedPips, window.availablePips));
            }
            Collections.sort(windowFractions);
            summary.windowUsedPipFractionMin = percentile(windowFractions, 0.0);
            summary.windowUsedPipFractionMedian = median(windowFractions);
            summary.windowUsedPipFractionP90 = percentile(windowFractions, 0.9);
            summary.windowUsedPipFractionMax = percentile(windowFractions, 1.0);
            return summary;
        }

    private static void countAvailablePips(
        Design design,
        BBox routeUtilizationBBox,
        Map<WindowKey, PressureWindowAccumulator> windows,
        EnrichmentOptions options,
        RoutePressureSummary summary
    ) {
        Tile[][] tiles = design.getDevice().getTiles();
        if (tiles == null) {
            return;
        }
        for (Tile[] row : tiles) {
            if (row == null) {
                continue;
            }
            for (Tile tile : row) {
                if (tile == null || !routeUtilizationBBox.contains(tile)) {
                    continue;
                }
                List<PIP> pips = tile.getPIPs();
                int availablePips = pips == null ? 0 : pips.size();
                summary.availablePipCount += availablePips;
                if (availablePips > 0) {
                    incrementAvailableWindowsContainingTile(
                        tile,
                        availablePips,
                        windows,
                        routeUtilizationBBox,
                        options
                    );
                }
            }
        }
    }

    private static Map<WindowKey, PressureWindowAccumulator> buildWindows(
        BBox bbox,
        int width,
        int height
    ) {
        Map<WindowKey, PressureWindowAccumulator> windows = new HashMap<>();
        int maxStartX = bbox.xmax - width + 1;
        int maxStartY = bbox.ymax - height + 1;
        if (maxStartX < bbox.xmin || maxStartY < bbox.ymin) {
            return windows;
        }
        for (int x = bbox.xmin; x <= maxStartX; x++) {
            for (int y = bbox.ymin; y <= maxStartY; y++) {
                WindowKey key = new WindowKey(x, y);
                windows.put(key, new PressureWindowAccumulator(key));
            }
        }
        return windows;
    }

    private static void incrementAvailableWindowsContainingTile(
        Tile tile,
        int availablePips,
        Map<WindowKey, PressureWindowAccumulator> windows,
        BBox bbox,
        EnrichmentOptions options
    ) {
        forEachWindowContainingTile(tile, bbox, options, windows, window -> {
            window.availablePips += availablePips;
        });
    }

    private static void incrementUsedWindowsContainingTile(
        Tile tile,
        Map<WindowKey, PressureWindowAccumulator> windows,
        BBox bbox,
        EnrichmentOptions options
    ) {
        forEachWindowContainingTile(tile, bbox, options, windows, window -> {
            window.usedPips++;
        });
    }

    private static void forEachWindowContainingTile(
        Tile tile,
        BBox bbox,
        EnrichmentOptions options,
        Map<WindowKey, PressureWindowAccumulator> windows,
        WindowConsumer consumer
    ) {
        if (windows.isEmpty()) {
            return;
        }
        int x = tile.getColumn();
        int y = tile.getRow();
        int minWindowX = Math.max(bbox.xmin, x - options.routePressureWindowWidth + 1);
        int maxWindowX = Math.min(x, bbox.xmax - options.routePressureWindowWidth + 1);
        int minWindowY = Math.max(bbox.ymin, y - options.routePressureWindowHeight + 1);
        int maxWindowY = Math.min(y, bbox.ymax - options.routePressureWindowHeight + 1);
        for (int windowX = minWindowX; windowX <= maxWindowX; windowX++) {
            for (int windowY = minWindowY; windowY <= maxWindowY; windowY++) {
                PressureWindowAccumulator window = windows.get(new WindowKey(windowX, windowY));
                if (window != null) {
                    consumer.accept(window);
                }
            }
        }
    }

    private static BBox expandedAndClamped(BBox bbox, int margin) {
        BBox expanded = new BBox();
        expanded.include(Math.max(0, bbox.xmin - margin), Math.max(0, bbox.ymin - margin));
        expanded.include(Math.max(0, bbox.xmax + margin), Math.max(0, bbox.ymax + margin));
        return expanded;
    }

    private static double fraction(long numerator, long denominator) {
        if (denominator <= 0L) {
            return 0.0;
        }
        return (double) numerator / (double) denominator;
    }

    private static double median(List<Double> sortedValues) {
        if (sortedValues.isEmpty()) {
            return 0.0;
        }
        int size = sortedValues.size();
        int middle = size / 2;
        if ((size % 2) == 1) {
            return sortedValues.get(middle);
        }
        return (sortedValues.get(middle - 1) + sortedValues.get(middle)) / 2.0;
    }

    private static double percentile(List<Double> sortedValues, double percentile) {
        if (sortedValues.isEmpty()) {
            return 0.0;
        }
        if (percentile <= 0.0) {
            return sortedValues.get(0);
        }
        if (percentile >= 1.0) {
            return sortedValues.get(sortedValues.size() - 1);
        }
        int index = (int) Math.ceil(percentile * sortedValues.size()) - 1;
        index = Math.max(0, Math.min(sortedValues.size() - 1, index));
        return sortedValues.get(index);
    }

    private interface WindowConsumer {
        void accept(PressureWindowAccumulator window);
    }
}
