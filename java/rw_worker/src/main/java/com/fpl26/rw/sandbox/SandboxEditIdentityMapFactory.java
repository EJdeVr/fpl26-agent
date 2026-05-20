package com.fpl26.rw.sandbox;

import java.util.LinkedHashMap;
import java.util.Map;

public final class SandboxEditIdentityMapFactory {
    private SandboxEditIdentityMapFactory() {
    }

    public static SandboxEditIdentityMap fromPlan(SandboxEditPlan plan) {
        if (plan == null) {
            return SandboxEditIdentityMap.empty();
        }
        Map<String, String> originalToCloneCells = new LinkedHashMap<>();
        Map<String, String> originalToReplacementNets = new LinkedHashMap<>();
        Map<String, String> movedSinkOriginalNets = new LinkedHashMap<>();
        Map<String, String> movedSinkEditedNets = new LinkedHashMap<>();
        Map<String, String> equivalentDriverNets = new LinkedHashMap<>();

        merge(originalToCloneCells, plan.identityMap().originalToCloneCellNames());
        merge(originalToReplacementNets, plan.identityMap().originalToReplacementNetNames());
        merge(movedSinkOriginalNets, plan.identityMap().movedSinkOriginalNetNames());
        merge(movedSinkEditedNets, plan.identityMap().movedSinkEditedNetNames());
        merge(equivalentDriverNets, plan.identityMap().equivalentDriverSourceToDestinationNetNames());

        for (CellCloneOp clone : plan.cellClones()) {
            if (clone != null && !clone.sourceCellName().isEmpty() && !clone.cloneCellName().isEmpty()) {
                originalToCloneCells.putIfAbsent(clone.sourceCellName(), clone.cloneCellName());
            }
        }
        for (ControlledFfCloneOp controlledClone : plan.controlledFfClones()) {
            if (controlledClone == null || controlledClone.sourceNetName().isEmpty()) {
                continue;
            }
            for (com.fpl26.rw.edit.ReplicationModels.SinkGroup group : controlledClone.sinkGroups()) {
                if (group == null || group.groupId == null || "original".equals(group.groupId)) {
                    continue;
                }
                for (String sinkPin : group.sinkPins) {
                    if (sinkPin != null && !sinkPin.isEmpty()) {
                        movedSinkOriginalNets.putIfAbsent(sinkPin, controlledClone.sourceNetName());
                    }
                }
            }
        }
        for (SinkMoveOp move : plan.sinkMoves()) {
            if (move == null || move.sinkCellName().isEmpty() || move.sinkPinName().isEmpty()) {
                continue;
            }
            String logicalPin = move.sinkCellName() + "/" + move.sinkPinName();
            if (!move.sourceNetName().isEmpty()) {
                movedSinkOriginalNets.putIfAbsent(logicalPin, move.sourceNetName());
            }
            if (!move.targetNetName().isEmpty()) {
                movedSinkEditedNets.putIfAbsent(logicalPin, move.targetNetName());
            }
        }
        return new SandboxEditIdentityMap(
            originalToCloneCells,
            originalToReplacementNets,
            movedSinkOriginalNets,
            movedSinkEditedNets,
            equivalentDriverNets
        );
    }

    private static void merge(Map<String, String> target, Map<String, String> values) {
        if (target == null || values == null) {
            return;
        }
        for (Map.Entry<String, String> entry : values.entrySet()) {
            String key = entry.getKey() == null ? "" : entry.getKey();
            String value = entry.getValue() == null ? "" : entry.getValue();
            if (!key.isEmpty() && !value.isEmpty()) {
                target.putIfAbsent(key, value);
            }
        }
    }
}
