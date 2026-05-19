package com.fpl26.rw.context;

import com.fpl26.rw.JsonSupport;

import java.util.ArrayList;
import java.util.Collection;
import java.util.List;

public record WorkerTimingContext(
    String criticalPathSource,
    List<WorkerCriticalPath> criticalPaths
) {
    public static final String VIVADO_CONTEST_PATHS = "vivado_contest_paths";

    public WorkerTimingContext {
        criticalPathSource = criticalPathSource == null || criticalPathSource.isEmpty()
            ? VIVADO_CONTEST_PATHS
            : criticalPathSource;
        criticalPaths = criticalPaths == null ? List.of() : List.copyOf(criticalPaths);
    }

    public static WorkerTimingContext empty() {
        return new WorkerTimingContext(VIVADO_CONTEST_PATHS, List.of());
    }

    public boolean hasCriticalPaths() {
        return !criticalPaths.isEmpty();
    }

    public int criticalPathCount() {
        return criticalPaths.size();
    }

    public List<String> pathJsonObjects() {
        List<String> objects = new ArrayList<>();
        for (WorkerCriticalPath path : criticalPaths) {
            if (path != null && !path.rawJson().isEmpty()) {
                objects.add(path.rawJson());
            }
        }
        return List.copyOf(objects);
    }

    public List<Integer> criticalPathIndices() {
        List<Integer> indices = new ArrayList<>();
        for (WorkerCriticalPath path : criticalPaths) {
            if (path != null) {
                indices.add(path.pathIndex());
            }
        }
        return List.copyOf(indices);
    }

    static List<String> copyStrings(Collection<String> values) {
        if (values == null || values.isEmpty()) {
            return List.of();
        }
        List<String> copy = new ArrayList<>();
        for (String value : values) {
            copy.add(value == null ? "" : value);
        }
        return List.copyOf(copy);
    }

    static WorkerCriticalPath parsePath(String pathJson) {
        List<String> nets = JsonSupport.stringArrayField(pathJson, "nets");
        List<String> sourcePins = JsonSupport.stringArrayField(pathJson, "net_source_pins");
        List<String> sinkPins = JsonSupport.stringArrayField(pathJson, "net_sink_pins");
        if (sourcePins.size() != nets.size() || sinkPins.size() != nets.size()) {
            throw new IllegalArgumentException(
                "critical path must provide one net_source_pins and net_sink_pins entry per net"
            );
        }
        List<WorkerCriticalPathSegment> segments = new ArrayList<>();
        for (int index = 0; index < nets.size(); index++) {
            if (sourcePins.get(index).isBlank() || sinkPins.get(index).isBlank()) {
                throw new IllegalArgumentException(
                    "critical path branch pin entries must be non-empty"
                );
            }
            segments.add(
                new WorkerCriticalPathSegment(
                    nets.get(index),
                    sourcePins.get(index),
                    sinkPins.get(index)
                )
            );
        }
        return new WorkerCriticalPath(
            JsonSupport.requiredIntField(pathJson, "path_index"),
            JsonSupport.requiredDoubleField(pathJson, "slack_ns"),
            JsonSupport.requiredDoubleField(pathJson, "requirement_ns"),
            JsonSupport.requiredDoubleField(pathJson, "datapath_delay_ns"),
            JsonSupport.requiredDoubleField(pathJson, "net_delay_ns"),
            JsonSupport.requiredDoubleField(pathJson, "logic_delay_ns"),
            JsonSupport.requiredIntField(pathJson, "logic_levels"),
            JsonSupport.requiredStringField(pathJson, "group"),
            JsonSupport.requiredStringField(pathJson, "startpoint_pin"),
            JsonSupport.requiredStringField(pathJson, "endpoint_pin"),
            JsonSupport.stringArrayField(pathJson, "pins"),
            JsonSupport.stringArrayField(pathJson, "cells"),
            segments,
            pathJson
        );
    }
}
