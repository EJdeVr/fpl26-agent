package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

final class CriticalNetReuseService {
    private final LoadGeometryService loadGeometryService = new LoadGeometryService();

    CriticalNetReuseResult compute(
        Design design,
        DcpAnalysisCache analysisCache,
        GroupMapping group,
        EnrichmentOptions options
    ) {
        int coveredPathCount = group.input.coveredSeedPaths.size();
        if (coveredPathCount <= 0) {
            throw new IllegalArgumentException(
                group.input.candidateGroupId + " has no covered seed paths for net reuse"
            );
        }
        Map<String, NetReuseAccumulator> accumulators = new LinkedHashMap<>();
        for (SeedPathInput seedPath : group.input.coveredSeedPaths) {
            Set<String> netsInPath = new LinkedHashSet<>();
            for (String netName : seedPath.orderedNets) {
                if (netName != null && !netName.isBlank()) {
                    netsInPath.add(netName);
                }
            }
            for (String netName : netsInPath) {
                accumulators.computeIfAbsent(netName, NetReuseAccumulator::new).pathCount++;
            }
        }
        List<NetReuseCandidate> candidates = new ArrayList<>();
        for (NetReuseAccumulator accumulator : accumulators.values()) {
            Net net = group.resolvedNetsByName.get(accumulator.netName);
            if (net == null) {
                net = analysisCache.netByName(design, accumulator.netName);
            }
            if (net == null) {
                continue;
            }
            candidates.add(
                new NetReuseCandidate(
                    accumulator.netName,
                    accumulator.pathCount,
                    net,
                    Math.max(0, net.getFanOut())
                )
            );
        }
        if (candidates.isEmpty()) {
            return CriticalNetReuseResult.zero(coveredPathCount);
        }
        candidates.sort(NetReuseCandidate.ORDER);
        NetReuseCandidate top = candidates.get(0);
        LoadGeometryResult loadGeometry = loadGeometryService.compute(
            top.net,
            options.maxHotNetSinkPins
        );
        if (top.fanout > 0 && loadGeometry.sinkPoints.isEmpty()) {
            throw new IllegalArgumentException(
                "critical_net_reuse selected net "
                    + top.netName
                    + " has fanout "
                    + top.fanout
                    + " but no resolved sink load tiles"
            );
        }
        BBox bbox = loadGeometry.loadBbox.hasAny()
            ? loadGeometry.loadBbox
            : zeroBbox();
        int spread = bbox.hasAny() ? (bbox.xmax - bbox.xmin) + (bbox.ymax - bbox.ymin) : 0;
        return new CriticalNetReuseResult(
            top.netName,
            top.pathCount,
            coveredPathCount,
            (double) top.pathCount / (double) coveredPathCount,
            top.fanout,
            bbox,
            spread,
            loadGeometry.loadGeometryStatus,
            loadGeometry.sinkScanLimit,
            loadGeometry.sinkScanSourceCount,
            loadGeometry.sinkScanInspectedCount,
            loadGeometry.sinkScanOmittedCount
        );
    }

    private static BBox zeroBbox() {
        BBox bbox = new BBox();
        bbox.include(0, 0);
        return bbox;
    }

    private static final class NetReuseAccumulator {
        final String netName;
        int pathCount;

        NetReuseAccumulator(String netName) {
            this.netName = netName;
        }
    }

    private static final class NetReuseCandidate {
        static final Comparator<NetReuseCandidate> ORDER =
            Comparator.comparingInt((NetReuseCandidate candidate) -> candidate.pathCount)
                .reversed()
                .thenComparing(Comparator.comparingInt((NetReuseCandidate candidate) -> candidate.fanout).reversed())
                .thenComparing(candidate -> candidate.netName);

        final String netName;
        final int pathCount;
        final Net net;
        final int fanout;

        NetReuseCandidate(String netName, int pathCount, Net net, int fanout) {
            this.netName = netName;
            this.pathCount = pathCount;
            this.net = net;
            this.fanout = fanout;
        }
    }
}
