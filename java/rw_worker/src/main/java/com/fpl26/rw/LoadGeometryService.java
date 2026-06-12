package com.fpl26.rw;

import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.Tile;

import java.util.ArrayList;
import java.util.List;

final class LoadGeometryService {
    LoadGeometryResult compute(Net net, int maxSinkPins) {
        if (maxSinkPins <= 0) {
            throw new IllegalArgumentException("maxSinkPins must be positive");
        }
        List<SinkPoint> sinkPoints = new ArrayList<>();
        BBox loadBbox = new BBox();
        int unresolvedLoadCount = 0;
        List<SitePinInst> sinkPins = net == null ? null : net.getSinkPins();
        int sinkScanSourceCount = sinkPins == null ? 0 : sinkPins.size();
        int sinkScanInspectedCount = 0;
        if (sinkPins != null) {
            int scanCount = Math.min(maxSinkPins, sinkPins.size());
            for (int index = 0; index < scanCount; index++) {
                SitePinInst sinkPin = sinkPins.get(index);
                sinkScanInspectedCount++;
                Tile tile = sinkPin == null ? null : sinkPin.getTile();
                if (tile == null) {
                    unresolvedLoadCount++;
                    continue;
                }
                sinkPoints.add(new SinkPoint(tile.getColumn(), tile.getRow()));
                loadBbox.include(tile);
            }
        }
        int sinkScanOmittedCount = Math.max(0, sinkScanSourceCount - sinkScanInspectedCount);
        boolean sampledMetricsAreExact = sinkPins != null && sinkScanOmittedCount == 0;
        String loadGeometryStatus;
        String samplingPolicy;
        if (sinkPins == null) {
            loadGeometryStatus = "unavailable";
            samplingPolicy = "sink_pins_unavailable";
        } else if (sinkScanOmittedCount > 0) {
            loadGeometryStatus = "sampled";
            samplingPolicy = "rapidwright_sink_order_prefix";
        } else if (sinkPoints.isEmpty() || !loadBbox.hasAny()) {
            loadGeometryStatus = "unavailable";
            samplingPolicy = "all_sinks";
        } else {
            loadGeometryStatus = "exact";
            samplingPolicy = "all_sinks";
        }
        String loadGeometryReason = null;
        if (sinkPoints.isEmpty() || !loadBbox.hasAny()) {
            loadGeometryReason = sinkScanOmittedCount > 0
                ? "no_resolved_sampled_load_tiles"
                : "no_resolved_load_tiles";
        }
        return new LoadGeometryResult(
            loadBbox,
            sinkPoints,
            unresolvedLoadCount,
            maxSinkPins,
            sinkScanSourceCount,
            sinkScanInspectedCount,
            sinkScanOmittedCount,
            loadGeometryStatus,
            samplingPolicy,
            loadGeometryReason,
            sampledMetricsAreExact,
            sinkPins != null && sinkScanOmittedCount > 0
        );
    }
}
