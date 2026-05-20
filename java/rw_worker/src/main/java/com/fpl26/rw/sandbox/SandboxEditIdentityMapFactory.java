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

        for (CellCloneOp clone : plan.cellClones()) {
            if (clone != null && !clone.sourceCellName().isEmpty() && !clone.cloneCellName().isEmpty()) {
                originalToCloneCells.putIfAbsent(clone.sourceCellName(), clone.cloneCellName());
            }
        }
        SandboxTimingIntent intent = plan.timingIntent();
        if (intent != null) {
            for (PathPinRemap remap : intent.pathPinRemaps()) {
                if (remap == null) {
                    continue;
                }
                String originalCell = cellName(remap.originalPinName());
                String replacementCell = cellName(remap.replacementPinName());
                if (!originalCell.isEmpty() && !replacementCell.isEmpty()) {
                    originalToCloneCells.putIfAbsent(originalCell, replacementCell);
                }
            }
            for (NetRemap remap : intent.netRemaps()) {
                if (remap == null) {
                    continue;
                }
                if (!remap.originalNetName().isEmpty() && !remap.replacementNetName().isEmpty()) {
                    originalToReplacementNets.putIfAbsent(
                        remap.originalNetName(),
                        remap.replacementNetName()
                    );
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

    private static String cellName(String logicalPin) {
        String safe = logicalPin == null ? "" : logicalPin;
        int slash = safe.lastIndexOf('/');
        return slash <= 0 ? "" : safe.substring(0, slash);
    }
}
