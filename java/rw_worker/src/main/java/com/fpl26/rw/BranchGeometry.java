package com.fpl26.rw;

import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.Node;

import java.util.Collections;
import java.util.List;
import java.util.Map;

final class BranchGeometry {
    static final String STATUS_RESOLVED = "resolved";
    static final String STATUS_UNRESOLVED = "unresolved";
    static final String STATUS_PARTIAL = "partial";

    final String status;
    final String reason;
    final String netName;
    final String sourcePinName;
    final String sinkPinName;
    final int netPipCount;
    final SitePinInst sourceSitePin;
    final SitePinInst sinkSitePin;
    final Node sourceNode;
    final Node sinkNode;
    final BranchWalk walk;
    final List<String> pipNames;
    final List<String> nodeNames;
    final List<String> routeTileKeys;
    final List<String> routePipKeys;
    final Map<String, Coordinate> routePipCoordinatesByKey;
    final int directDistanceTiles;
    final int routedLengthTiles;
    final double detourRatio;
    final String sourceResolutionMode;
    final String sinkResolutionMode;
    final BranchDiagnostics diagnostics;

    private BranchGeometry(
        String status,
        String reason,
        String netName,
        String sourcePinName,
        String sinkPinName,
        int netPipCount,
        SitePinInst sourceSitePin,
        SitePinInst sinkSitePin,
        Node sourceNode,
        Node sinkNode,
        BranchWalk walk,
        List<String> pipNames,
        List<String> nodeNames,
        List<String> routeTileKeys,
        List<String> routePipKeys,
        Map<String, Coordinate> routePipCoordinatesByKey,
        int directDistanceTiles,
        int routedLengthTiles,
        double detourRatio,
        String sourceResolutionMode,
        String sinkResolutionMode,
        BranchDiagnostics diagnostics
    ) {
        this.status = status;
        this.reason = reason == null ? "" : reason;
        this.netName = netName == null ? "" : netName;
        this.sourcePinName = sourcePinName == null ? "" : sourcePinName;
        this.sinkPinName = sinkPinName == null ? "" : sinkPinName;
        this.netPipCount = netPipCount;
        this.sourceSitePin = sourceSitePin;
        this.sinkSitePin = sinkSitePin;
        this.sourceNode = sourceNode;
        this.sinkNode = sinkNode;
        this.walk = walk;
        this.pipNames = pipNames == null ? Collections.emptyList() : List.copyOf(pipNames);
        this.nodeNames = nodeNames == null ? Collections.emptyList() : List.copyOf(nodeNames);
        this.routeTileKeys =
            routeTileKeys == null ? Collections.emptyList() : List.copyOf(routeTileKeys);
        this.routePipKeys =
            routePipKeys == null ? Collections.emptyList() : List.copyOf(routePipKeys);
        this.routePipCoordinatesByKey =
            routePipCoordinatesByKey == null
                ? Collections.emptyMap()
                : Map.copyOf(routePipCoordinatesByKey);
        this.directDistanceTiles = directDistanceTiles;
        this.routedLengthTiles = routedLengthTiles;
        this.detourRatio = detourRatio;
        this.sourceResolutionMode = sourceResolutionMode == null ? "" : sourceResolutionMode;
        this.sinkResolutionMode = sinkResolutionMode == null ? "" : sinkResolutionMode;
        this.diagnostics = diagnostics;
    }

    static BranchGeometry resolved(
        BranchGeometryKey key,
        int netPipCount,
        SitePinInst sourceSitePin,
        SitePinInst sinkSitePin,
        Node sourceNode,
        Node sinkNode,
        BranchWalk walk,
        List<String> pipNames,
        List<String> nodeNames,
        List<String> routeTileKeys,
        List<String> routePipKeys,
        Map<String, Coordinate> routePipCoordinatesByKey,
        int directDistanceTiles,
        int routedLengthTiles,
        double detourRatio,
        String sourceResolutionMode,
        String sinkResolutionMode,
        String reason,
        BranchDiagnostics diagnostics
    ) {
        return new BranchGeometry(
            STATUS_RESOLVED,
            reason,
            key.netName,
            key.sourcePinName,
            key.sinkPinName,
            netPipCount,
            sourceSitePin,
            sinkSitePin,
            sourceNode,
            sinkNode,
            walk,
            pipNames,
            nodeNames,
            routeTileKeys,
            routePipKeys,
            routePipCoordinatesByKey,
            directDistanceTiles,
            routedLengthTiles,
            detourRatio,
            sourceResolutionMode,
            sinkResolutionMode,
            diagnostics
        );
    }

    static BranchGeometry partial(
        BranchGeometryKey key,
        String reason,
        int netPipCount,
        SitePinInst sourceSitePin,
        SitePinInst sinkSitePin,
        Node sourceNode,
        Node sinkNode,
        BranchWalk walk,
        int directDistanceTiles,
        String sourceResolutionMode,
        String sinkResolutionMode
    ) {
        return new BranchGeometry(
            STATUS_PARTIAL,
            reason,
            key.netName,
            key.sourcePinName,
            key.sinkPinName,
            netPipCount,
            sourceSitePin,
            sinkSitePin,
            sourceNode,
            sinkNode,
            walk,
            Collections.emptyList(),
            Collections.emptyList(),
            Collections.emptyList(),
            Collections.emptyList(),
            Collections.emptyMap(),
            directDistanceTiles,
            walk == null ? 0 : walk.routedPathLength,
            1.0,
            sourceResolutionMode,
            sinkResolutionMode,
            null
        );
    }

    static BranchGeometry unresolved(
        BranchGeometryKey key,
        String reason,
        int netPipCount
    ) {
        return unresolved(key, reason, netPipCount, null, null, null, null, "", "");
    }

    static BranchGeometry unresolved(
        BranchGeometryKey key,
        String reason,
        int netPipCount,
        SitePinInst sourceSitePin,
        SitePinInst sinkSitePin,
        Node sourceNode,
        Node sinkNode,
        String sourceResolutionMode,
        String sinkResolutionMode
    ) {
        return new BranchGeometry(
            STATUS_UNRESOLVED,
            reason,
            key.netName,
            key.sourcePinName,
            key.sinkPinName,
            netPipCount,
            sourceSitePin,
            sinkSitePin,
            sourceNode,
            sinkNode,
            null,
            Collections.emptyList(),
            Collections.emptyList(),
            Collections.emptyList(),
            Collections.emptyList(),
            Collections.emptyMap(),
            directDistance(sourceSitePin, sinkSitePin),
            0,
            1.0,
            sourceResolutionMode,
            sinkResolutionMode,
            null
        );
    }

    private static int directDistance(SitePinInst sourceSitePin, SitePinInst sinkSitePin) {
        if (
            sourceSitePin == null
                || sinkSitePin == null
                || sourceSitePin.getTile() == null
                || sinkSitePin.getTile() == null
        ) {
            return 0;
        }
        return sourceSitePin.getTile().getManhattanDistance(sinkSitePin.getTile());
    }
}

final class BranchDiagnostics {
    final String selectedSourceSitePin;
    final String selectedSinkSitePin;
    final String sourceNode;
    final String sinkNode;
    final List<String> sourceCandidateSitePins;
    final List<String> sinkCandidateSitePins;
    final String resolvedSourceSitePin;
    final String resolvedSinkSitePin;
    final String resolvedSourceNode;
    final String resolvedSinkNode;
    final boolean resolvedWithAlternateSitePin;
    final int pairCount;
    final int nullNodeCount;
    final int limitedCount;
    final int siteInternalCount;

    BranchDiagnostics(
        String selectedSourceSitePin,
        String selectedSinkSitePin,
        String sourceNode,
        String sinkNode,
        List<String> sourceCandidateSitePins,
        List<String> sinkCandidateSitePins,
        String resolvedSourceSitePin,
        String resolvedSinkSitePin,
        String resolvedSourceNode,
        String resolvedSinkNode,
        int pairCount,
        int nullNodeCount,
        int limitedCount,
        int siteInternalCount
    ) {
        this.selectedSourceSitePin = selectedSourceSitePin == null ? "" : selectedSourceSitePin;
        this.selectedSinkSitePin = selectedSinkSitePin == null ? "" : selectedSinkSitePin;
        this.sourceNode = sourceNode == null ? "" : sourceNode;
        this.sinkNode = sinkNode == null ? "" : sinkNode;
        this.sourceCandidateSitePins =
            sourceCandidateSitePins == null
                ? Collections.emptyList()
                : List.copyOf(sourceCandidateSitePins);
        this.sinkCandidateSitePins =
            sinkCandidateSitePins == null
                ? Collections.emptyList()
                : List.copyOf(sinkCandidateSitePins);
        this.resolvedSourceSitePin = resolvedSourceSitePin == null ? "" : resolvedSourceSitePin;
        this.resolvedSinkSitePin = resolvedSinkSitePin == null ? "" : resolvedSinkSitePin;
        this.resolvedSourceNode = resolvedSourceNode == null ? "" : resolvedSourceNode;
        this.resolvedSinkNode = resolvedSinkNode == null ? "" : resolvedSinkNode;
        this.resolvedWithAlternateSitePin = (
            !this.resolvedSourceSitePin.isEmpty()
                && !this.resolvedSourceSitePin.equals(this.selectedSourceSitePin)
        )
            || (
                !this.resolvedSinkSitePin.isEmpty()
                    && !this.resolvedSinkSitePin.equals(this.selectedSinkSitePin)
            );
        this.pairCount = pairCount;
        this.nullNodeCount = nullNodeCount;
        this.limitedCount = limitedCount;
        this.siteInternalCount = siteInternalCount;
    }
}
