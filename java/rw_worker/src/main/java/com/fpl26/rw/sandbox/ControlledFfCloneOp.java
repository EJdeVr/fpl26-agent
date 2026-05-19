package com.fpl26.rw.sandbox;

import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;

import java.util.List;

public record ControlledFfCloneOp(
    String replicationType,
    String sourceCellName,
    String sourceNetName,
    String driverPin,
    int selectedReplicaCount,
    String clusterPolicy,
    List<PlacementTarget> placementTargets,
    List<SinkGroup> sinkGroups,
    RecoveredSinkSet recoveredOriginalSinks
) {
    public ControlledFfCloneOp {
        replicationType = safeString(replicationType);
        sourceCellName = safeString(sourceCellName);
        sourceNetName = safeString(sourceNetName);
        driverPin = safeString(driverPin);
        selectedReplicaCount = Math.max(0, selectedReplicaCount);
        clusterPolicy = safeString(clusterPolicy);
        placementTargets = placementTargets == null ? List.of() : List.copyOf(placementTargets);
        sinkGroups = sinkGroups == null ? List.of() : List.copyOf(sinkGroups);
        recoveredOriginalSinks = recoveredOriginalSinks == null
            ? RecoveredSinkSet.error("controlled FF sandbox op lacks recovered sink evidence")
            : recoveredOriginalSinks;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
