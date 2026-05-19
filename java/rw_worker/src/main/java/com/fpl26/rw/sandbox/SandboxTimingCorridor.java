package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerCriticalPath;

import java.util.Collection;
import java.util.List;

public record SandboxTimingCorridor(
    List<WorkerCriticalPath> criticalPaths,
    List<String> sourceNetNames,
    List<String> createdOrDestinationNetNames,
    List<String> boundaryInputNetNames,
    List<String> movedSinkPinNames,
    List<String> victimExistingNetNames
) {
    /*
     * Generic timing input for the sandbox. The critical paths come from the
     * worker-level Vivado timing context; the remaining lists are edit anchors
     * supplied by tactic lowering. The sandbox uses them to select bounded
     * Vivado path skeletons and resolve those skeletons after a sandbox edit.
     *
     * This record deliberately carries roles rather than tactic names. FF, LUT,
     * short-cone, ED, and future edits all describe the nets they relieve, the
     * nets they create or burden, and the moved sink pins. The timing engine then
     * applies one generic skeleton-delta rule.
     */
    public SandboxTimingCorridor {
        criticalPaths = criticalPaths == null ? List.of() : List.copyOf(criticalPaths);
        sourceNetNames = copyStrings(sourceNetNames);
        createdOrDestinationNetNames = copyStrings(createdOrDestinationNetNames);
        boundaryInputNetNames = copyStrings(boundaryInputNetNames);
        movedSinkPinNames = copyStrings(movedSinkPinNames);
        victimExistingNetNames = copyStrings(victimExistingNetNames);
    }

    public static SandboxTimingCorridor empty() {
        return new SandboxTimingCorridor(
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of()
        );
    }

    private static List<String> copyStrings(Collection<String> values) {
        if (values == null || values.isEmpty()) {
            return List.of();
        }
        return values.stream()
            .filter(value -> value != null && !value.isEmpty())
            .distinct()
            .toList();
    }
}
