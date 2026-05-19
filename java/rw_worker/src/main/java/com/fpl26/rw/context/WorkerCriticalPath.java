package com.fpl26.rw.context;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public record WorkerCriticalPath(
    int pathIndex,
    double slackNs,
    double requirementNs,
    double datapathDelayNs,
    double netDelayNs,
    double logicDelayNs,
    int logicLevels,
    String group,
    String startpointPin,
    String endpointPin,
    List<String> pinNames,
    List<String> cellNames,
    List<WorkerCriticalPathSegment> segments,
    String rawJson
) {
    public WorkerCriticalPath {
        group = safeString(group);
        startpointPin = safeString(startpointPin);
        endpointPin = safeString(endpointPin);
        pinNames = copyStrings(pinNames);
        cellNames = copyStrings(cellNames);
        segments = segments == null ? List.of() : List.copyOf(segments);
        rawJson = safeString(rawJson);
    }

    public List<String> netNames() {
        List<String> names = new ArrayList<>();
        for (WorkerCriticalPathSegment segment : segments) {
            if (segment != null && !segment.netName().isEmpty()) {
                names.add(segment.netName());
            }
        }
        return List.copyOf(names);
    }

    public List<String> netSourcePinNames() {
        List<String> names = new ArrayList<>();
        for (WorkerCriticalPathSegment segment : segments) {
            names.add(segment == null ? "" : segment.sourcePinName());
        }
        return List.copyOf(names);
    }

    public List<String> netSinkPinNames() {
        List<String> names = new ArrayList<>();
        for (WorkerCriticalPathSegment segment : segments) {
            names.add(segment == null ? "" : segment.sinkPinName());
        }
        return List.copyOf(names);
    }

    public Map<String, Object> toSummaryMap() {
        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("path_index", pathIndex);
        summary.put("slack_ns", slackNs);
        summary.put("datapath_delay_ns", datapathDelayNs);
        summary.put("startpoint_pin", startpointPin);
        summary.put("endpoint_pin", endpointPin);
        summary.put("net_count", segments.size());
        summary.put("segment_count", segments.size());
        return summary;
    }

    private static List<String> copyStrings(Collection<String> values) {
        if (values == null || values.isEmpty()) {
            return List.of();
        }
        List<String> copy = new ArrayList<>();
        for (String value : values) {
            copy.add(safeString(value));
        }
        return List.copyOf(copy);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
