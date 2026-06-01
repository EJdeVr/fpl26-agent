package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.util.HashMap;
import java.util.Map;
import java.util.Optional;
import java.util.function.Supplier;

public final class DcpAnalysisCache {
    private final Map<String, Optional<Net>> netLookupByName = new HashMap<>();
    private final Map<String, Optional<Cell>> cellLookupByName = new HashMap<>();
    private final Map<String, RoutedNetGraph> routedNetGraphsByNetName = new HashMap<>();
    private final Map<BranchGeometryKey, BranchGeometry> branchGeometryByKey = new HashMap<>();
    private final MutableCacheMetrics metrics = new MutableCacheMetrics();

    public Net netByName(Design design, String netName) {
        if (design == null || netName == null || netName.isBlank()) {
            return null;
        }
        Optional<Net> cached = netLookupByName.get(netName);
        if (cached != null) {
            metrics.netLookupHits++;
            return cached.orElse(null);
        }
        Net net = design.getNet(netName);
        metrics.netLookupMisses++;
        netLookupByName.put(netName, Optional.ofNullable(net));
        return net;
    }

    public Cell cellByName(Design design, String cellName) {
        if (design == null || cellName == null || cellName.isBlank()) {
            return null;
        }
        Optional<Cell> cached = cellLookupByName.get(cellName);
        if (cached != null) {
            metrics.cellLookupHits++;
            return cached.orElse(null);
        }
        Cell cell = design.getCell(cellName);
        metrics.cellLookupMisses++;
        cellLookupByName.put(cellName, Optional.ofNullable(cell));
        return cell;
    }

    public RoutedNetGraph routedNetGraph(Net net) {
        if (net == null || net.getName() == null || net.getName().isBlank()) {
            return null;
        }
        String netName = net.getName();
        RoutedNetGraph cached = routedNetGraphsByNetName.get(netName);
        if (cached != null) {
            metrics.routedNetGraphHits++;
            return cached;
        }
        RoutedNetGraph graph = new RoutedNetGraph(net);
        metrics.routedNetGraphMisses++;
        metrics.routedNetGraphPipsInspected += graph.pipsInspected;
        routedNetGraphsByNetName.put(netName, graph);
        return graph;
    }

    public BranchGeometry cachedBranchGeometry(
        BranchGeometryKey key,
        Supplier<BranchGeometry> supplier
    ) {
        BranchGeometry cached = branchGeometryByKey.get(key);
        if (cached != null) {
            metrics.branchGeometryHits++;
            return cached;
        }
        BranchGeometry geometry = supplier.get();
        metrics.branchGeometryMisses++;
        branchGeometryByKey.put(key, geometry);
        return geometry;
    }

    public CacheMetrics snapshotMetrics() {
        return new CacheMetrics(metrics);
    }

    private static final class MutableCacheMetrics {
        private long cellLookupHits;
        private long cellLookupMisses;
        private long netLookupHits;
        private long netLookupMisses;
        private long routedNetGraphHits;
        private long routedNetGraphMisses;
        private long routedNetGraphPipsInspected;
        private long branchGeometryHits;
        private long branchGeometryMisses;
    }

    public static final class CacheMetrics {
        public final long cellLookupHits;
        public final long cellLookupMisses;
        public final long netLookupHits;
        public final long netLookupMisses;
        public final long routedNetGraphHits;
        public final long routedNetGraphMisses;
        public final long routedNetGraphPipsInspected;
        public final long branchGeometryHits;
        public final long branchGeometryMisses;

        private CacheMetrics(MutableCacheMetrics metrics) {
            this.cellLookupHits = metrics.cellLookupHits;
            this.cellLookupMisses = metrics.cellLookupMisses;
            this.netLookupHits = metrics.netLookupHits;
            this.netLookupMisses = metrics.netLookupMisses;
            this.routedNetGraphHits = metrics.routedNetGraphHits;
            this.routedNetGraphMisses = metrics.routedNetGraphMisses;
            this.routedNetGraphPipsInspected = metrics.routedNetGraphPipsInspected;
            this.branchGeometryHits = metrics.branchGeometryHits;
            this.branchGeometryMisses = metrics.branchGeometryMisses;
        }
    }
}
