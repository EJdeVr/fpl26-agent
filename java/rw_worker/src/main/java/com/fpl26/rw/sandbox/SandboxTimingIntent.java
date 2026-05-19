package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerCriticalPath;

import java.util.Collection;
import java.util.List;

public record SandboxTimingIntent(
    List<WorkerCriticalPath> criticalPaths,
    List<String> affectedNetNames,
    List<String> reroutedNetNames,
    List<String> movedCellNames,
    List<String> movedPinNames,
    List<String> movedSinkPinNames,
    List<String> createdOrDestinationNetNames,
    List<String> burdenedExistingNetNames,
    List<String> boundaryNetNames,
    List<PathPinRemap> pathPinRemaps,
    List<NetRemap> netRemaps
) {
    /*
     * Generic timing contract for sandboxable edits.
     *
     * Critical paths are worker-level Vivado skeletons and define the fixed
     * timing ensemble. The remaining fields are resolution hints: nets the edit
     * changes or reroutes, cells/pins it moves, sinks it rewires, nets it
     * creates/burdens, and explicit logical remaps for cloned/replaced path
     * pins. They must not be used as path-selection filters. The sandbox times
     * the same top-K ensemble for no-op and edited copies, using these hints
     * only to resolve how old skeleton segments map onto the edited design.
     */
    public SandboxTimingIntent {
        criticalPaths = criticalPaths == null ? List.of() : List.copyOf(criticalPaths);
        affectedNetNames = copyStrings(affectedNetNames);
        reroutedNetNames = copyStrings(reroutedNetNames);
        movedCellNames = copyStrings(movedCellNames);
        movedPinNames = copyStrings(movedPinNames);
        movedSinkPinNames = copyStrings(movedSinkPinNames);
        createdOrDestinationNetNames = copyStrings(createdOrDestinationNetNames);
        burdenedExistingNetNames = copyStrings(burdenedExistingNetNames);
        boundaryNetNames = copyStrings(boundaryNetNames);
        pathPinRemaps = pathPinRemaps == null ? List.of() : List.copyOf(pathPinRemaps);
        netRemaps = netRemaps == null ? List.of() : List.copyOf(netRemaps);
    }

    public static SandboxTimingIntent empty() {
        return new SandboxTimingIntent(
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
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
