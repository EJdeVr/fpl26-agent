package com.fpl26.rw.sandbox;

import java.util.Collection;
import java.util.List;

public record SandboxTimingCorridor(
    List<String> criticalPathNetNames,
    List<String> sourceNetNames,
    List<String> createdOrDestinationNetNames,
    List<String> boundaryInputNetNames,
    List<String> movedSinkPinNames,
    List<String> victimExistingNetNames
) {
    public SandboxTimingCorridor {
        criticalPathNetNames = copyStrings(criticalPathNetNames);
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
