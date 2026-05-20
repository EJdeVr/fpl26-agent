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
    List<BurdenProbePath> burdenProbePaths,
    List<String> burdenProbeSinkPinNames,
    List<PathPinRemap> pathPinRemaps,
    List<NetRemap> netRemaps
) {
    /*
     * Generic timing contract for sandboxable edits.
     *
     * Critical paths are worker-level Vivado skeletons and define the relief
     * side of the bounded ensemble. Existing affected/rerouted/boundary/burden
     * nets can also seed comparable burden probes. The remaining fields are
     * resolution hints: cells/pins it moves, sinks it rewires, nets it creates
     * or burdens, explicit existing sink branches that should be probed for
     * burden, and logical remaps for cloned/replaced path pins. These fields
     * must not be used as candidate-specific path filters or weights.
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
        burdenProbePaths = burdenProbePaths == null ? List.of() : List.copyOf(burdenProbePaths);
        burdenProbeSinkPinNames = copyStrings(burdenProbeSinkPinNames);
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
