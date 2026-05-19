package com.fpl26.rw.sandbox;

import java.util.List;

public record SandboxEditPlan(
    String candidateId,
    List<CellCloneOp> cellClones,
    List<CellPlaceOp> cellPlacements,
    List<PinDisconnectOp> pinDisconnects,
    List<PinConnectOp> pinConnects,
    List<SinkMoveOp> sinkMoves,
    List<NetCreateOp> netCreates,
    List<NetUnrouteOp> netUnroutes,
    List<NetFanoutCutOp> netFanoutCuts,
    RouteRepairScopeSpec repairScope,
    SandboxTimingCorridor timingCorridor,
    int expectedChangedCells,
    int expectedChangedNets,
    int expectedChangedSinks,
    String proofManifestId
) {
    public SandboxEditPlan {
        candidateId = safeString(candidateId);
        cellClones = cellClones == null ? List.of() : List.copyOf(cellClones);
        cellPlacements = cellPlacements == null ? List.of() : List.copyOf(cellPlacements);
        pinDisconnects = pinDisconnects == null ? List.of() : List.copyOf(pinDisconnects);
        pinConnects = pinConnects == null ? List.of() : List.copyOf(pinConnects);
        sinkMoves = sinkMoves == null ? List.of() : List.copyOf(sinkMoves);
        netCreates = netCreates == null ? List.of() : List.copyOf(netCreates);
        netUnroutes = netUnroutes == null ? List.of() : List.copyOf(netUnroutes);
        netFanoutCuts = netFanoutCuts == null ? List.of() : List.copyOf(netFanoutCuts);
        repairScope = repairScope == null ? RouteRepairScopeSpec.none() : repairScope;
        timingCorridor = timingCorridor == null ? SandboxTimingCorridor.empty() : timingCorridor;
        expectedChangedCells = Math.max(0, expectedChangedCells);
        expectedChangedNets = Math.max(0, expectedChangedNets);
        expectedChangedSinks = Math.max(0, expectedChangedSinks);
        proofManifestId = safeString(proofManifestId);
    }

    public static SandboxEditPlan noop(String candidateId) {
        return noop(candidateId, SandboxTimingCorridor.empty());
    }

    public static SandboxEditPlan noop(String candidateId, SandboxTimingCorridor timingCorridor) {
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
            RouteRepairScopeSpec.none(),
            timingCorridor,
            0,
            0,
            0,
            ""
        );
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
