package com.fpl26.rw.sandbox;

import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;
import com.fpl26.rw.edit.RouteRepair;
import com.xilinx.rapidwright.design.Design;

import java.nio.file.Path;
import java.util.List;
import java.util.Map;

public final class SandboxWorker {
    public SandboxMeasurement measureOriginal(Path originalDcp) {
        return measure(originalDcp, SandboxEditPlan.noop("original_noop"), true);
    }

    public SandboxMeasurement runEdit(Path originalDcp, SandboxEditPlan plan) {
        return measure(originalDcp, plan, false);
    }

    private SandboxMeasurement measure(
        Path originalDcp,
        SandboxEditPlan plan,
        boolean originalNoop
    ) {
        String candidateId = plan == null || plan.candidateId().isEmpty()
            ? "unnamed_sandbox_candidate"
            : plan.candidateId();
        try {
            Design sandboxDesign = Design.readCheckpoint(originalDcp);
            SandboxEditApplier.ApplySummary applySummary = originalNoop
                ? new SandboxEditApplier.ApplySummary(0, 0, 0)
                : SandboxEditApplier.apply(sandboxDesign, plan);
            RouteRepairResult routeRepair = originalNoop
                ? RouteRepairResult.notRun()
                : repairSelectedNetsIfRequested(sandboxDesign, plan.repairScope());
            SandboxTimingMeasurement.TimingSnapshot timing =
                SandboxTimingMeasurement.measure(
                    sandboxDesign,
                    plan == null || plan.repairScope() == null
                        ? List.of()
                        : plan.repairScope().affectedNetNames()
                );
            String exceptionClass = timing.exceptionClass();
            String exceptionMessage = timing.exceptionMessage();
            boolean routeSucceeded = routeRepair.routeRepairSucceeded();
            return new SandboxMeasurement(
                candidateId,
                originalNoop,
                true,
                routeSucceeded,
                routeRepair.routeRepairStatus(),
                0,
                routeRepair.unroutedPinCountAfter(),
                timing.criticalPathDelayPs(),
                timing.criticalPathPipCount(),
                timing.criticalPathSpan(),
                timing.destinationOrNewNetFanout(),
                timing.destinationOrNewNetSpan(),
                applySummary.changedCells(),
                applySummary.changedNets(),
                applySummary.changedSinks(),
                exceptionClass,
                exceptionMessage,
                routeRepair.routeRepairEvidence()
            );
        } catch (RuntimeException exc) {
            return SandboxMeasurement.failure(
                candidateId,
                originalNoop,
                exc.getClass().getName(),
                exc.getMessage() == null ? "" : exc.getMessage()
            );
        }
    }

    private static RouteRepairResult repairSelectedNetsIfRequested(
        Design sandboxDesign,
        RouteRepairScopeSpec repairScope
    ) {
        if (
            repairScope == null
                || !repairScope.repairUnroutedPins()
                || repairScope.affectedNetNames().isEmpty()
        ) {
            return RouteRepairResult.notRun();
        }
        RwRouteRepairEvidence evidence =
            RouteRepair.repairUnroutedPinsOnSelectedNetsWithRwRoute(
                sandboxDesign,
                repairScope.affectedNetNames()
            );
        String routeStatus = routeStatus(evidence);
        return new RouteRepairResult(
            routeStatus,
            routeRepairSucceeded(evidence, routeStatus),
            evidence.afterPins.size(),
            evidence.toMap()
        );
    }

    private static boolean routeRepairSucceeded(RwRouteRepairEvidence evidence, String routeStatus) {
        return evidence != null
            && "ok".equals(evidence.status)
            && evidence.afterPins.isEmpty()
            && !"partial_repair_failed".equals(routeStatus);
    }

    private static String routeStatus(RwRouteRepairEvidence evidence) {
        if (evidence == null) {
            return "not_run";
        }
        Object rawDiagnostics = evidence.diagnostics.get("selected_net_repair_route_status");
        if (rawDiagnostics != null) {
            return String.valueOf(rawDiagnostics);
        }
        if (evidence.afterPins.isEmpty()) {
            return evidence.beforePins.isEmpty() ? "clean_no_unrouted_pins" : "partial_repair_run";
        }
        return "partial_repair_incomplete";
    }

    private record RouteRepairResult(
        String routeRepairStatus,
        boolean routeRepairSucceeded,
        int unroutedPinCountAfter,
        Map<String, Object> routeRepairEvidence
    ) {
        private static RouteRepairResult notRun() {
            return new RouteRepairResult("not_run", true, 0, Map.of());
        }
    }
}
