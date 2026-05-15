package com.fpl26.rw;

import com.fpl26.rw.dto.EditRequest;
import com.fpl26.rw.dto.EditResponse;
import com.fpl26.rw.edit.ClusteredReplicationService;
import com.fpl26.rw.edit.DetourMoveService;
import com.fpl26.rw.edit.RouteLocalizationService;

import java.io.IOException;
import java.util.List;

public final class EditService {
    private final DcpStore store;
    private final ClusteredReplicationService clusteredReplication;
    private final DetourMoveService detourMove;
    private final RouteLocalizationService routeLocalization;

    public EditService(DcpStore store) {
        this.store = store;
        this.clusteredReplication = new ClusteredReplicationService(store);
        this.detourMove = new DetourMoveService(store);
        this.routeLocalization = new RouteLocalizationService(store);
    }

    public EditResponse describeShell(EditRequest request) {
        return new EditResponse(request.editId, false, List.of(), "Use schema-backed edit commands");
    }

    public String clusteredReplicationPlan(String paramsJson) {
        return clusteredReplication.plan(paramsJson);
    }

    public String clusteredReplicationApply(String paramsJson) {
        return clusteredReplication.apply(paramsJson);
    }

    public String detourMovePlan(String paramsJson) {
        return detourMove.plan(paramsJson);
    }

    public String detourMoveApply(String paramsJson) {
        return detourMove.apply(paramsJson);
    }

    public String selectiveRerouteLocalizeUnroute(String paramsJson) throws IOException {
        return routeLocalization.localizeUnroute(paramsJson);
    }

    static String replicationPlannerContractJson(
        String actionId,
        String sourceIdentityJson,
        List<String> allowedReplicationTypes,
        int timingPathCount
    ) {
        return ClusteredReplicationService.replicationPlannerContractJson(
            actionId,
            sourceIdentityJson,
            allowedReplicationTypes,
            timingPathCount
        );
    }

    static String regionAwareSinkPartitionPolicyJsonForTest() {
        return ClusteredReplicationService.regionAwareSinkPartitionPolicyJsonForTest();
    }

    static String lutCloneResponseShapeJsonForTest() {
        return ClusteredReplicationService.lutCloneResponseShapeJsonForTest();
    }

    static String planClusteredReplicationCandidateFromFactsForTest(
        String actionId,
        String sourceIdentityJson,
        String actionParamsJson,
        List<String> allowedReplicationTypes,
        int coneCellCount,
        int coneDepth,
        boolean coneEvidenceOk,
        boolean placementEvidenceOk
    ) {
        return ClusteredReplicationService.planClusteredReplicationCandidateFromFactsForTest(
            actionId,
            sourceIdentityJson,
            actionParamsJson,
            allowedReplicationTypes,
            coneCellCount,
            coneDepth,
            coneEvidenceOk,
            placementEvidenceOk
        );
    }

    static boolean preferShortConeForPlanner(
        int coneCellCount,
        boolean lutReplicationAllowed,
        boolean coneEvidenceOk
    ) {
        return ClusteredReplicationService.preferShortConeForPlanner(
            coneCellCount,
            lutReplicationAllowed,
            coneEvidenceOk
        );
    }

    static String equivalentAlternativeNetSafetyErrorFromFacts(
        String sourceNetName,
        String alternativeNetName,
        boolean sameAsSource,
        boolean staticNet,
        boolean clockNet,
        boolean fixedRoute
    ) {
        return ClusteredReplicationService.equivalentAlternativeNetSafetyErrorFromFacts(
            sourceNetName,
            alternativeNetName,
            sameAsSource,
            staticNet,
            clockNet,
            fixedRoute
        );
    }

    static String unsafeShortConeBoundaryNetReasonFromFacts(
        String sourcePin,
        String boundaryNetName,
        boolean staticNet,
        boolean clockNet,
        boolean fixedRoute,
        int fanout,
        int sinkPinCount
    ) {
        return ClusteredReplicationService.unsafeShortConeBoundaryNetReasonFromFacts(
            sourcePin,
            boundaryNetName,
            staticNet,
            clockNet,
            fixedRoute,
            fanout,
            sinkPinCount
        );
    }
}
