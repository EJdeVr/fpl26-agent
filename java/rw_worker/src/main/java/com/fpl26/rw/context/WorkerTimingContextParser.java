package com.fpl26.rw.context;

import com.fpl26.rw.JsonSupport;

import java.util.ArrayList;
import java.util.List;

public final class WorkerTimingContextParser {
    private WorkerTimingContextParser() {
    }

    public static WorkerTimingContext parse(String timingContextJson) {
        if (timingContextJson == null || timingContextJson.isBlank()) {
            return WorkerTimingContext.empty();
        }
        String pathsJson = JsonSupport.optionalArrayField(timingContextJson, "critical_paths");
        if (pathsJson.isEmpty()) {
            return WorkerTimingContext.empty();
        }
        List<String> pathObjects = JsonSupport.objectArrayItems(pathsJson);
        List<WorkerCriticalPath> paths = new ArrayList<>();
        for (String pathJson : pathObjects) {
            paths.add(WorkerTimingContext.parsePath(pathJson));
        }
        String source = JsonSupport.optionalStringField(
            timingContextJson,
            "critical_path_source"
        );
        if (source.isEmpty()) {
            source = WorkerTimingContext.VIVADO_CONTEST_PATHS;
        }
        return new WorkerTimingContext(source, paths);
    }
}
