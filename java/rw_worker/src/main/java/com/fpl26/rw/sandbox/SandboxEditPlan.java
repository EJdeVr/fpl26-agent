package com.fpl26.rw.sandbox;

import java.util.List;

public record SandboxEditPlan(
    String candidateId,
    List<CellCloneOp> cellClones,
    List<CellPlaceOp> cellPlacements,
    List<ControlledFfCloneOp> controlledFfClones,
    List<PinDisconnectOp> pinDisconnects,
    List<PinConnectOp> pinConnects,
    List<SinkMoveOp> sinkMoves,
    List<NetCreateOp> netCreates,
    List<NetUnrouteOp> netUnroutes,
    List<NetFanoutCutOp> netFanoutCuts,
    RouteRepairScopeSpec repairScope,
    SandboxTimingIntent timingIntent,
    List<SandboxAffectedBranchSeed> affectedBranchSeeds,
    int expectedChangedCells,
    int expectedChangedNets,
    int expectedChangedSinks,
    String proofManifestId
) {
    public SandboxEditPlan {
        candidateId = safeString(candidateId);
        cellClones = cellClones == null ? List.of() : List.copyOf(cellClones);
        cellPlacements = cellPlacements == null ? List.of() : List.copyOf(cellPlacements);
        controlledFfClones = controlledFfClones == null
            ? List.of()
            : List.copyOf(controlledFfClones);
        pinDisconnects = pinDisconnects == null ? List.of() : List.copyOf(pinDisconnects);
        pinConnects = pinConnects == null ? List.of() : List.copyOf(pinConnects);
        sinkMoves = sinkMoves == null ? List.of() : List.copyOf(sinkMoves);
        netCreates = netCreates == null ? List.of() : List.copyOf(netCreates);
        netUnroutes = netUnroutes == null ? List.of() : List.copyOf(netUnroutes);
        netFanoutCuts = netFanoutCuts == null ? List.of() : List.copyOf(netFanoutCuts);
        repairScope = repairScope == null ? RouteRepairScopeSpec.none() : repairScope;
        timingIntent = timingIntent == null ? SandboxTimingIntent.empty() : timingIntent;
        affectedBranchSeeds = affectedBranchSeeds == null ? List.of() : List.copyOf(affectedBranchSeeds);
        expectedChangedCells = Math.max(0, expectedChangedCells);
        expectedChangedNets = Math.max(0, expectedChangedNets);
        expectedChangedSinks = Math.max(0, expectedChangedSinks);
        proofManifestId = safeString(proofManifestId);
    }

    public static SandboxEditPlan noop(String candidateId) {
        return noop(candidateId, SandboxTimingIntent.empty());
    }

    public static SandboxEditPlan noop(String candidateId, SandboxTimingIntent timingIntent) {
        return new SandboxEditPlan(
            candidateId,
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            List.of(),
            RouteRepairScopeSpec.none(),
            timingIntent,
            List.of(),
            0,
            0,
            0,
            ""
        );
    }

    public SandboxEditPlan withCandidateId(String candidateId) {
        return new SandboxEditPlan(
            candidateId,
            cellClones,
            cellPlacements,
            controlledFfClones,
            pinDisconnects,
            pinConnects,
            sinkMoves,
            netCreates,
            netUnroutes,
            netFanoutCuts,
            repairScope,
            timingIntent,
            affectedBranchSeeds,
            expectedChangedCells,
            expectedChangedNets,
            expectedChangedSinks,
            proofManifestId
        );
    }

    public SandboxEditPlan withTimingIntent(SandboxTimingIntent timingIntent) {
        return new SandboxEditPlan(
            candidateId,
            cellClones,
            cellPlacements,
            controlledFfClones,
            pinDisconnects,
            pinConnects,
            sinkMoves,
            netCreates,
            netUnroutes,
            netFanoutCuts,
            repairScope,
            timingIntent,
            affectedBranchSeeds,
            expectedChangedCells,
            expectedChangedNets,
            expectedChangedSinks,
            proofManifestId
        );
    }

    public SandboxEditPlan withAffectedBranchSeeds(List<SandboxAffectedBranchSeed> affectedBranchSeeds) {
        return new SandboxEditPlan(
            candidateId,
            cellClones,
            cellPlacements,
            controlledFfClones,
            pinDisconnects,
            pinConnects,
            sinkMoves,
            netCreates,
            netUnroutes,
            netFanoutCuts,
            repairScope,
            timingIntent,
            affectedBranchSeeds,
            expectedChangedCells,
            expectedChangedNets,
            expectedChangedSinks,
            proofManifestId
        );
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
