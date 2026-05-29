package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.edif.EDIFHierPortInst;
import com.xilinx.rapidwright.edif.EDIFNetlist;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

final class SeedPathBranchResolver {
    private static final String SCHEMA_VERSION = "seed_path_branch_resolution_diagnostic_v1";
    private static final String SOURCE = "RapidWright ordered timing pins";

    private SeedPathBranchResolver() {
    }

    static ResolutionReport resolve(Design design, String paramsJson) {
        List<SeedPathInput> seedPaths = parseSeedPaths(paramsJson);
        List<PathResolution> pathResults = new ArrayList<>();
        List<ResolvedSegment> resolvedSegments = new ArrayList<>();
        Map<String, Integer> unresolvedReasonCounts = new LinkedHashMap<>();
        int adjacentPairCount = 0;
        int interCellPairCount = 0;
        int skippedSameCellPairCount = 0;
        int unresolvedPairCount = 0;
        int maxResolvedSegmentsPerPath = 0;

        for (SeedPathInput seedPath : seedPaths) {
            PathResolution result = resolvePath(design, seedPath);
            pathResults.add(result);
            adjacentPairCount += result.adjacentPairCount;
            interCellPairCount += result.interCellPairCount;
            skippedSameCellPairCount += result.skippedSameCellPairCount;
            unresolvedPairCount += result.unresolvedPairs.size();
            maxResolvedSegmentsPerPath = Math.max(
                maxResolvedSegmentsPerPath,
                result.resolvedSegments.size()
            );
            for (UnresolvedPair unresolved : result.unresolvedPairs) {
                unresolvedReasonCounts.put(
                    unresolved.reason,
                    unresolvedReasonCounts.getOrDefault(unresolved.reason, 0) + 1
                );
            }
            resolvedSegments.addAll(result.resolvedSegments);
        }

        resolvedSegments.sort(
            Comparator.comparingInt((ResolvedSegment segment) -> segment.pathRank)
                .thenComparing(segment -> segment.pathId)
                .thenComparingInt(segment -> segment.segmentIndex)
        );
        return new ResolutionReport(
            seedPaths.size(),
            adjacentPairCount,
            interCellPairCount,
            skippedSameCellPairCount,
            resolvedSegments.size(),
            unresolvedPairCount,
            maxResolvedSegmentsPerPath,
            pathResults,
            resolvedSegments,
            unresolvedReasonCounts
        );
    }

    private static PathResolution resolvePath(Design design, SeedPathInput seedPath) {
        List<String> orderedCells = deriveOrderedCells(seedPath.orderedPins);
        List<ResolvedSegment> resolvedSegments = new ArrayList<>();
        List<UnresolvedPair> unresolvedPairs = new ArrayList<>();
        int adjacentPairCount = Math.max(0, seedPath.orderedPins.size() - 1);
        int interCellPairCount = 0;
        int skippedSameCellPairCount = 0;
        for (int index = 0; index + 1 < seedPath.orderedPins.size(); index++) {
            String fromPinName = seedPath.orderedPins.get(index);
            String toPinName = seedPath.orderedPins.get(index + 1);
            String fromCellName = cellNameFromPin(fromPinName);
            String toCellName = cellNameFromPin(toPinName);
            if (fromCellName != null && fromCellName.equals(toCellName)) {
                skippedSameCellPairCount++;
                continue;
            }
            interCellPairCount++;
            PairResolution pair = resolvePair(design, fromPinName, toPinName);
            if (pair.segment != null) {
                pair.segment.pathId = seedPath.pathId;
                pair.segment.pathRank = seedPath.pathRank;
                pair.segment.segmentIndex = resolvedSegments.size();
                resolvedSegments.add(pair.segment);
            } else {
                unresolvedPairs.add(
                    new UnresolvedPair(
                        index,
                        fromPinName,
                        toPinName,
                        pair.reason,
                        pair.detail
                    )
                );
            }
        }
        String firstDataSourcePin = resolvedSegments.isEmpty()
            ? ""
            : resolvedSegments.get(0).sourcePin;
        String captureDataPin = resolvedSegments.isEmpty()
            ? ""
            : resolvedSegments.get(resolvedSegments.size() - 1).sinkPin;
        return new PathResolution(
            seedPath,
            orderedCells,
            adjacentPairCount,
            interCellPairCount,
            skippedSameCellPairCount,
            resolvedSegments,
            unresolvedPairs,
            firstDataSourcePin,
            captureDataPin
        );
    }

    private static PairResolution resolvePair(
        Design design,
        String fromPinName,
        String toPinName
    ) {
        PinResolution fromPin = resolveLogicalPin(design, fromPinName);
        PinResolution toPin = resolveLogicalPin(design, toPinName);
        List<OrientedBranch> branches = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        int nullNetPairs = 0;
        if (!fromPin.sitePins.isEmpty() && !toPin.sitePins.isEmpty()) {
            for (SitePinInst fromSitePin : fromPin.sitePins) {
                Net fromNet = safeNet(fromSitePin);
                for (SitePinInst toSitePin : toPin.sitePins) {
                    Net toNet = safeNet(toSitePin);
                    if (fromNet == null || toNet == null) {
                        nullNetPairs++;
                        continue;
                    }
                    if (!fromNet.equals(toNet)) {
                        continue;
                    }
                    OrientedBranch branch = orientBranch(
                        fromPinName,
                        fromSitePin,
                        toPinName,
                        toSitePin,
                        fromNet
                    );
                    if (branch == null) {
                        continue;
                    }
                    String key = branch.net.getName()
                        + "\n"
                        + branch.sourcePinName
                        + "\n"
                        + branch.sinkPinName;
                    if (seen.add(key)) {
                        branches.add(branch);
                    }
                }
            }
        }
        if (branches.isEmpty()) {
            ResolvedSegment logicalNetSegment = resolveLogicalNetSegment(
                design,
                fromPinName,
                toPinName
            );
            if (logicalNetSegment != null) {
                return PairResolution.resolved(logicalNetSegment);
            }
            if (fromPin.sitePins.isEmpty()) {
                return PairResolution.unresolved(fromPin.reason, fromPinName);
            }
            if (toPin.sitePins.isEmpty()) {
                return PairResolution.unresolved(toPin.reason, toPinName);
            }
            if (nullNetPairs > 0) {
                return PairResolution.unresolved(
                    "net_unresolved",
                    "candidate pair had null physical net"
                );
            }
            return PairResolution.unresolved(
                "no_shared_net",
                "no candidate site pin pair shares a physical net"
            );
        }
        if (branches.size() > 1) {
            return PairResolution.unresolved(
                "ambiguous_shared_net",
                "candidate site pin pairs resolve to multiple branches"
            );
        }
        OrientedBranch branch = branches.get(0);
        return PairResolution.resolved(
            new ResolvedSegment(
                "",
                0,
                0,
                branch.net.getName(),
                branch.sourcePinName,
                branch.sinkPinName
            )
        );
    }

    private static ResolvedSegment resolveLogicalNetSegment(
        Design design,
        String fromPinName,
        String toPinName
    ) {
        EDIFNetlist netlist = design.getNetlist();
        if (netlist == null) {
            return null;
        }
        EDIFHierPortInst fromPort = safeHierPortInst(netlist, fromPinName);
        EDIFHierPortInst toPort = safeHierPortInst(netlist, toPinName);
        if (fromPort == null || toPort == null) {
            return null;
        }
        Net fromNet = safePhysicalNetFromPin(netlist, fromPort, design);
        Net toNet = safePhysicalNetFromPin(netlist, toPort, design);
        if (fromNet != null && fromNet.equals(toNet)) {
            return new ResolvedSegment("", 0, 0, fromNet.getName(), fromPinName, toPinName);
        }
        String fromHierNetName = safeHierarchicalNetName(fromPort);
        String toHierNetName = safeHierarchicalNetName(toPort);
        if (
            fromHierNetName != null
                && fromHierNetName.equals(toHierNetName)
                && !fromHierNetName.isBlank()
        ) {
            Net physical = design.getNet(fromHierNetName);
            if (physical != null) {
                return new ResolvedSegment("", 0, 0, physical.getName(), fromPinName, toPinName);
            }
            return new ResolvedSegment("", 0, 0, fromHierNetName, fromPinName, toPinName);
        }
        return null;
    }

    private static EDIFHierPortInst safeHierPortInst(EDIFNetlist netlist, String pinName) {
        try {
            return netlist.getHierPortInstFromName(pinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static Net safePhysicalNetFromPin(
        EDIFNetlist netlist,
        EDIFHierPortInst port,
        Design design
    ) {
        try {
            return netlist.getPhysicalNetFromPin(port, design);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static String safeHierarchicalNetName(EDIFHierPortInst port) {
        try {
            return port.getHierarchicalNetName();
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static OrientedBranch orientBranch(
        String fromPinName,
        SitePinInst fromSitePin,
        String toPinName,
        SitePinInst toSitePin,
        Net net
    ) {
        if (fromSitePin.isOutPin() && !toSitePin.isOutPin()) {
            return new OrientedBranch(net, fromPinName, toPinName);
        }
        if (toSitePin.isOutPin() && !fromSitePin.isOutPin()) {
            return new OrientedBranch(net, toPinName, fromPinName);
        }
        SitePinInst netSource = safeSource(net);
        if (netSource != null) {
            if (netSource.equals(fromSitePin) && containsSitePin(net.getSinkPins(), toSitePin)) {
                return new OrientedBranch(net, fromPinName, toPinName);
            }
            if (netSource.equals(toSitePin) && containsSitePin(net.getSinkPins(), fromSitePin)) {
                return new OrientedBranch(net, toPinName, fromPinName);
            }
        }
        return null;
    }

    private static PinResolution resolveLogicalPin(Design design, String pinName) {
        if (pinName == null || pinName.isBlank()) {
            return PinResolution.unresolved("pin_name_empty");
        }
        String cellName = cellNameFromPin(pinName);
        String logicalPinName = logicalPinNameFromPin(pinName);
        if (cellName == null || logicalPinName == null) {
            return PinResolution.unresolved("top_level_or_pseudo_pin");
        }
        Cell cell = design.getCell(cellName);
        if (cell == null) {
            return PinResolution.unresolved("cell_not_found");
        }
        SiteInst siteInst = cell.getSiteInst();
        if (siteInst == null) {
            return PinResolution.unresolved("cell_unplaced");
        }
        LinkedHashSet<SitePinInst> pins = new LinkedHashSet<>();
        addPin(pins, CandidateGroupMapper.safeSitePinFromLogicalPin(cell, logicalPinName));
        addPin(pins, CandidateGroupMapper.sitePinFromPhysicalMapping(cell, logicalPinName));
        try {
            for (String sitePinName : cell.getAllCorrespondingSitePinNames(logicalPinName)) {
                addPin(pins, siteInst.getSitePinInst(sitePinName));
            }
        } catch (RuntimeException ignored) {
            // Optional alternate-pin expansion; deterministic fallback remains the direct mappings.
        }
        if (pins.isEmpty()) {
            return PinResolution.unresolved("logical_pin_mapping_not_found");
        }
        return PinResolution.resolved(new ArrayList<>(pins));
    }

    private static void addPin(LinkedHashSet<SitePinInst> pins, SitePinInst pin) {
        if (pin != null) {
            pins.add(pin);
        }
    }

    private static Net safeNet(SitePinInst pin) {
        try {
            return pin.getNet();
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static SitePinInst safeSource(Net net) {
        try {
            return net.getSource();
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static boolean containsSitePin(List<SitePinInst> pins, SitePinInst pin) {
        return pins != null && pins.contains(pin);
    }

    private static List<String> deriveOrderedCells(List<String> orderedPins) {
        LinkedHashSet<String> cells = new LinkedHashSet<>();
        for (String pinName : orderedPins) {
            String cellName = cellNameFromPin(pinName);
            if (cellName != null && !cellName.isBlank()) {
                cells.add(cellName);
            }
        }
        return new ArrayList<>(cells);
    }

    private static List<SeedPathInput> parseSeedPaths(String paramsJson) {
        String arrayJson = JsonSupport.requiredArrayField(paramsJson, "seed_paths");
        List<String> seedJsons = JsonSupport.objectArrayItems(arrayJson);
        List<SeedPathInput> seedPaths = new ArrayList<>();
        Set<String> seenPathIds = new HashSet<>();
        for (String seedJson : seedJsons) {
            String pathId = JsonSupport.requiredStringField(seedJson, "path_id");
            if (!seenPathIds.add(pathId)) {
                throw new IllegalArgumentException("Duplicate seed path id: " + pathId);
            }
            int pathRank = JsonSupport.requiredStrictIntField(seedJson, "path_rank");
            if (pathRank <= 0) {
                throw new IllegalArgumentException("path_rank must be positive");
            }
            double slackNs = JsonSupport.requiredDoubleField(seedJson, "slack_ns");
            if (!Double.isFinite(slackNs)) {
                throw new IllegalArgumentException("slack_ns must be finite");
            }
            String startpoint = JsonSupport.requiredStringField(
                seedJson,
                "timing_startpoint_pin"
            );
            String endpoint = JsonSupport.requiredStringField(
                seedJson,
                "timing_endpoint_pin"
            );
            List<String> orderedPins = JsonSupport.stringArrayField(seedJson, "ordered_pins");
            if (orderedPins.isEmpty()) {
                throw new IllegalArgumentException("ordered_pins must be non-empty");
            }
            seedPaths.add(
                new SeedPathInput(pathId, pathRank, slackNs, startpoint, endpoint, orderedPins)
            );
        }
        seedPaths.sort(
            Comparator.comparingInt((SeedPathInput path) -> path.pathRank)
                .thenComparing(path -> path.pathId)
        );
        return seedPaths;
    }

    private static String cellNameFromPin(String pinName) {
        if (pinName == null) {
            return null;
        }
        int slashIndex = pinName.lastIndexOf('/');
        if (slashIndex <= 0) {
            return null;
        }
        return pinName.substring(0, slashIndex);
    }

    private static String logicalPinNameFromPin(String pinName) {
        if (pinName == null) {
            return null;
        }
        int slashIndex = pinName.lastIndexOf('/');
        if (slashIndex <= 0 || slashIndex == pinName.length() - 1) {
            return null;
        }
        return pinName.substring(slashIndex + 1);
    }

    private static void appendFieldName(StringBuilder builder, String name) {
        if (builder.length() > 0) {
            char previous = builder.charAt(builder.length() - 1);
            if (previous != '{' && previous != '[' && previous != ':') {
                builder.append(",");
            }
        }
        builder.append("\"").append(JsonSupport.escape(name)).append("\":");
    }

    private static void appendStringField(StringBuilder builder, String name, String value) {
        appendFieldName(builder, name);
        builder.append("\"").append(JsonSupport.escape(value == null ? "" : value)).append("\"");
    }

    private static void appendIntField(StringBuilder builder, String name, int value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static void appendDoubleField(StringBuilder builder, String name, double value) {
        appendFieldName(builder, name);
        builder.append(Double.toString(value));
    }

    private static void appendStringArrayField(
        StringBuilder builder,
        String fieldName,
        List<String> values
    ) {
        appendFieldName(builder, fieldName);
        builder.append("[");
        for (int index = 0; index < values.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            builder.append("\"").append(JsonSupport.escape(values.get(index))).append("\"");
        }
        builder.append("]");
    }

    static final class ResolutionReport {
        final int requestedSeedPathCount;
        final int adjacentPairCount;
        final int interCellPairCount;
        final int skippedSameCellPairCount;
        final int resolvedSegmentCount;
        final int unresolvedPairCount;
        final int maxResolvedSegmentsPerPath;
        final List<PathResolution> seedPaths;
        final List<ResolvedSegment> resolvedSegments;
        final Map<String, Integer> unresolvedReasonCounts;

        private ResolutionReport(
            int requestedSeedPathCount,
            int adjacentPairCount,
            int interCellPairCount,
            int skippedSameCellPairCount,
            int resolvedSegmentCount,
            int unresolvedPairCount,
            int maxResolvedSegmentsPerPath,
            List<PathResolution> seedPaths,
            List<ResolvedSegment> resolvedSegments,
            Map<String, Integer> unresolvedReasonCounts
        ) {
            this.requestedSeedPathCount = requestedSeedPathCount;
            this.adjacentPairCount = adjacentPairCount;
            this.interCellPairCount = interCellPairCount;
            this.skippedSameCellPairCount = skippedSameCellPairCount;
            this.resolvedSegmentCount = resolvedSegmentCount;
            this.unresolvedPairCount = unresolvedPairCount;
            this.maxResolvedSegmentsPerPath = maxResolvedSegmentsPerPath;
            this.seedPaths = seedPaths;
            this.resolvedSegments = resolvedSegments;
            this.unresolvedReasonCounts = unresolvedReasonCounts;
        }

        String toJsonObject() {
            StringBuilder builder = new StringBuilder();
            builder.append("{");
            appendStringField(builder, "schema_version", SCHEMA_VERSION);
            appendStringField(builder, "status", "ok");
            appendStringField(builder, "source", SOURCE);
            appendIntField(builder, "requested_seed_path_count", requestedSeedPathCount);
            appendIntField(builder, "adjacent_pair_count", adjacentPairCount);
            appendIntField(builder, "inter_cell_pair_count", interCellPairCount);
            appendIntField(builder, "skipped_same_cell_pair_count", skippedSameCellPairCount);
            appendIntField(builder, "resolved_segment_count", resolvedSegmentCount);
            appendIntField(builder, "unresolved_pair_count", unresolvedPairCount);
            appendIntField(builder, "max_resolved_segments_per_path", maxResolvedSegmentsPerPath);
            appendReasonCounts(builder, unresolvedReasonCounts);
            appendFieldName(builder, "seed_paths");
            builder.append("[");
            for (int index = 0; index < seedPaths.size(); index++) {
                if (index > 0) {
                    builder.append(",");
                }
                seedPaths.get(index).appendJson(builder);
            }
            builder.append("]");
            appendFieldName(builder, "segments");
            builder.append("[");
            for (int index = 0; index < resolvedSegments.size(); index++) {
                if (index > 0) {
                    builder.append(",");
                }
                resolvedSegments.get(index).appendJson(builder);
            }
            builder.append("]");
            builder.append("}");
            return builder.toString();
        }

        String toSummaryJsonObject() {
            StringBuilder builder = new StringBuilder();
            builder.append("{");
            appendStringField(builder, "schema_version", SCHEMA_VERSION);
            appendStringField(builder, "status", "ok");
            appendStringField(builder, "source", SOURCE);
            appendIntField(builder, "requested_seed_path_count", requestedSeedPathCount);
            appendIntField(builder, "adjacent_pair_count", adjacentPairCount);
            appendIntField(builder, "inter_cell_pair_count", interCellPairCount);
            appendIntField(builder, "skipped_same_cell_pair_count", skippedSameCellPairCount);
            appendIntField(builder, "resolved_segment_count", resolvedSegmentCount);
            appendIntField(builder, "unresolved_pair_count", unresolvedPairCount);
            appendIntField(builder, "max_resolved_segments_per_path", maxResolvedSegmentsPerPath);
            appendReasonCounts(builder, unresolvedReasonCounts);
            builder.append("}");
            return builder.toString();
        }

        private static void appendReasonCounts(
            StringBuilder builder,
            Map<String, Integer> reasonCounts
        ) {
            appendFieldName(builder, "unresolved_reason_counts");
            builder.append("{");
            List<String> reasons = new ArrayList<>(reasonCounts.keySet());
            Collections.sort(reasons);
            for (String reason : reasons) {
                appendIntField(builder, reason, reasonCounts.get(reason));
            }
            builder.append("}");
        }
    }

    static final class ResolvedSegment {
        String pathId;
        int pathRank;
        int segmentIndex;
        final String netName;
        final String sourcePin;
        final String sinkPin;

        private ResolvedSegment(
            String pathId,
            int pathRank,
            int segmentIndex,
            String netName,
            String sourcePin,
            String sinkPin
        ) {
            this.pathId = pathId;
            this.pathRank = pathRank;
            this.segmentIndex = segmentIndex;
            this.netName = netName;
            this.sourcePin = sourcePin;
            this.sinkPin = sinkPin;
        }

        private void appendJson(StringBuilder builder) {
            builder.append("{");
            appendStringField(builder, "path_id", pathId);
            appendIntField(builder, "path_rank", pathRank);
            appendIntField(builder, "segment_index", segmentIndex);
            appendStringField(builder, "net_name", netName);
            appendStringField(builder, "source_pin", sourcePin);
            appendStringField(builder, "sink_pin", sinkPin);
            builder.append("}");
        }
    }

    private static final class SeedPathInput {
        final String pathId;
        final int pathRank;
        final double slackNs;
        final String timingStartpointPin;
        final String timingEndpointPin;
        final List<String> orderedPins;

        private SeedPathInput(
            String pathId,
            int pathRank,
            double slackNs,
            String timingStartpointPin,
            String timingEndpointPin,
            List<String> orderedPins
        ) {
            this.pathId = pathId;
            this.pathRank = pathRank;
            this.slackNs = slackNs;
            this.timingStartpointPin = timingStartpointPin;
            this.timingEndpointPin = timingEndpointPin;
            this.orderedPins = orderedPins;
        }
    }

    private static final class PathResolution {
        final SeedPathInput input;
        final List<String> orderedCells;
        final int adjacentPairCount;
        final int interCellPairCount;
        final int skippedSameCellPairCount;
        final List<ResolvedSegment> resolvedSegments;
        final List<UnresolvedPair> unresolvedPairs;
        final String firstDataSourcePin;
        final String captureDataPin;

        private PathResolution(
            SeedPathInput input,
            List<String> orderedCells,
            int adjacentPairCount,
            int interCellPairCount,
            int skippedSameCellPairCount,
            List<ResolvedSegment> resolvedSegments,
            List<UnresolvedPair> unresolvedPairs,
            String firstDataSourcePin,
            String captureDataPin
        ) {
            this.input = input;
            this.orderedCells = orderedCells;
            this.adjacentPairCount = adjacentPairCount;
            this.interCellPairCount = interCellPairCount;
            this.skippedSameCellPairCount = skippedSameCellPairCount;
            this.resolvedSegments = resolvedSegments;
            this.unresolvedPairs = unresolvedPairs;
            this.firstDataSourcePin = firstDataSourcePin;
            this.captureDataPin = captureDataPin;
        }

        private void appendJson(StringBuilder builder) {
            builder.append("{");
            appendStringField(builder, "path_id", input.pathId);
            appendIntField(builder, "path_rank", input.pathRank);
            appendDoubleField(builder, "slack_ns", input.slackNs);
            appendStringField(builder, "timing_startpoint_pin", input.timingStartpointPin);
            appendStringField(builder, "timing_endpoint_pin", input.timingEndpointPin);
            appendStringArrayField(builder, "ordered_cells", orderedCells);
            appendStringArrayField(builder, "ordered_pins", input.orderedPins);
            appendStringArrayField(builder, "ordered_nets", segmentNets());
            appendStringArrayField(builder, "net_source_pins", segmentSources());
            appendStringArrayField(builder, "net_sink_pins", segmentSinks());
            appendStringField(builder, "first_data_source_pin", firstDataSourcePin);
            appendStringField(builder, "capture_data_pin", captureDataPin);
            appendIntField(builder, "adjacent_pair_count", adjacentPairCount);
            appendIntField(builder, "inter_cell_pair_count", interCellPairCount);
            appendIntField(builder, "skipped_same_cell_pair_count", skippedSameCellPairCount);
            appendIntField(builder, "resolved_segment_count", resolvedSegments.size());
            appendIntField(builder, "unresolved_pair_count", unresolvedPairs.size());
            appendFieldName(builder, "unresolved_pairs");
            builder.append("[");
            for (int index = 0; index < unresolvedPairs.size(); index++) {
                if (index > 0) {
                    builder.append(",");
                }
                unresolvedPairs.get(index).appendJson(builder);
            }
            builder.append("]");
            builder.append("}");
        }

        private List<String> segmentNets() {
            List<String> values = new ArrayList<>();
            for (ResolvedSegment segment : resolvedSegments) {
                values.add(segment.netName);
            }
            return values;
        }

        private List<String> segmentSources() {
            List<String> values = new ArrayList<>();
            for (ResolvedSegment segment : resolvedSegments) {
                values.add(segment.sourcePin);
            }
            return values;
        }

        private List<String> segmentSinks() {
            List<String> values = new ArrayList<>();
            for (ResolvedSegment segment : resolvedSegments) {
                values.add(segment.sinkPin);
            }
            return values;
        }
    }

    private static final class UnresolvedPair {
        final int pairIndex;
        final String fromPin;
        final String toPin;
        final String reason;
        final String detail;

        private UnresolvedPair(
            int pairIndex,
            String fromPin,
            String toPin,
            String reason,
            String detail
        ) {
            this.pairIndex = pairIndex;
            this.fromPin = fromPin;
            this.toPin = toPin;
            this.reason = reason;
            this.detail = detail;
        }

        private void appendJson(StringBuilder builder) {
            builder.append("{");
            appendIntField(builder, "pair_index", pairIndex);
            appendStringField(builder, "from_pin", fromPin);
            appendStringField(builder, "to_pin", toPin);
            appendStringField(builder, "reason", reason);
            appendStringField(builder, "detail", detail);
            builder.append("}");
        }
    }

    private static final class PinResolution {
        final List<SitePinInst> sitePins;
        final String reason;

        private PinResolution(List<SitePinInst> sitePins, String reason) {
            this.sitePins = sitePins;
            this.reason = reason;
        }

        static PinResolution resolved(List<SitePinInst> sitePins) {
            return new PinResolution(sitePins, "");
        }

        static PinResolution unresolved(String reason) {
            return new PinResolution(Collections.emptyList(), reason);
        }
    }

    private static final class PairResolution {
        final ResolvedSegment segment;
        final String reason;
        final String detail;

        private PairResolution(ResolvedSegment segment, String reason, String detail) {
            this.segment = segment;
            this.reason = reason;
            this.detail = detail;
        }

        static PairResolution resolved(ResolvedSegment segment) {
            return new PairResolution(segment, "", "");
        }

        static PairResolution unresolved(String reason, String detail) {
            return new PairResolution(null, reason, detail);
        }
    }

    private static final class OrientedBranch {
        final Net net;
        final String sourcePinName;
        final String sinkPinName;

        private OrientedBranch(Net net, String sourcePinName, String sinkPinName) {
            this.net = net;
            this.sourcePinName = sourcePinName;
            this.sinkPinName = sinkPinName;
        }
    }
}
