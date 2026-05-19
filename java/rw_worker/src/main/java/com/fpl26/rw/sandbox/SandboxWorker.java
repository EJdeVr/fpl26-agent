package com.fpl26.rw.sandbox;

import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;
import com.fpl26.rw.edit.RouteRepair;
import com.xilinx.rapidwright.design.Design;

import java.nio.file.Path;
import java.util.List;
import java.util.Map;

public final class SandboxWorker {
    public SandboxMeasurement measureOriginal(
        Path originalDcp,
        SandboxEditPlan noopPlan,
        int candidateOrder,
        String comparisonGroupId
    ) {
        return measure(
            originalDcp,
            noopPlan == null ? SandboxEditPlan.noop("original_noop") : noopPlan,
            true,
            candidateOrder,
            comparisonGroupId
        );
    }

    public SandboxMeasurement runEdit(Path originalDcp, SandboxEditPlan plan, int candidateOrder) {
        return runEdit(
            originalDcp,
            plan,
            candidateOrder,
            plan == null ? "" : plan.candidateId()
        );
    }

    public SandboxMeasurement runEdit(
        Path originalDcp,
        SandboxEditPlan plan,
        int candidateOrder,
        String comparisonGroupId
    ) {
        return measure(
            originalDcp,
            plan,
            false,
            candidateOrder,
            comparisonGroupId
        );
    }

    private SandboxMeasurement measure(
        Path originalDcp,
        SandboxEditPlan plan,
        boolean originalNoop,
        int candidateOrder,
        String comparisonGroupId
    ) {
        String candidateId = plan == null || plan.candidateId().isEmpty()
            ? "unnamed_sandbox_candidate"
            : plan.candidateId();
        long startedAtEpochMs = System.currentTimeMillis();
        long startedNs = System.nanoTime();
        try {
            Design sandboxDesign = Design.readCheckpoint(originalDcp);
            SandboxEditApplier.ApplySummary applySummary = originalNoop
                ? new SandboxEditApplier.ApplySummary(0, 0, 0)
                : SandboxEditApplier.apply(sandboxDesign, plan);
            RouteRepairResult routeRepair = originalNoop
                ? RouteRepairResult.notRun()
                : repairIfRequested(sandboxDesign, plan);
            SandboxTimingMeasurement.TimingSnapshot timing =
                SandboxTimingMeasurement.measure(
                    sandboxDesign,
                    plan == null ? SandboxTimingCorridor.empty() : plan.timingCorridor()
                );
            String exceptionClass = timing.exceptionClass();
            String exceptionMessage = timing.exceptionMessage();
            boolean routeSucceeded = routeRepair.routeRepairSucceeded();
            long endedAtEpochMs = System.currentTimeMillis();
            return new SandboxMeasurement(
                candidateId,
                candidateOrder,
                comparisonGroupId,
                originalNoop,
                true,
                routeSucceeded,
                routeRepair.routeRepairStatus(),
                0,
                routeRepair.unroutedPinCountAfter(),
                timing.criticalPathDelayPs(),
                timing.timingScope(),
                timing.delaySource(),
                timing.corridorStatus(),
                timing.corridorNetCount(),
                timing.corridorTotalPipCount(),
                timing.corridorMaxFanout(),
                timing.corridorMaxPipCount(),
                timing.corridorCriticalPathCount(),
                timing.corridorCriticalPathSegmentCount(),
                timing.corridorMissingNetCount(),
                timing.corridorSkippedClockOrStaticNetCount(),
                timing.criticalPathPipCount(),
                timing.criticalPathSpan(),
                timing.destinationOrNewNetFanout(),
                timing.destinationOrNewNetSpan(),
                applySummary.changedCells(),
                applySummary.changedNets(),
                applySummary.changedSinks(),
                startedAtEpochMs,
                endedAtEpochMs,
                elapsedMs(startedNs),
                failureClassification(
                    true,
                    routeSucceeded,
                    0,
                    routeRepair.unroutedPinCountAfter(),
                    timing.criticalPathDelayPs(),
                    exceptionClass
                ),
                exceptionClass,
                exceptionMessage,
                routeRepair.routeRepairEvidence()
            );
        } catch (RuntimeException exc) {
            long endedAtEpochMs = System.currentTimeMillis();
            return SandboxMeasurement.failure(
                candidateId,
                candidateOrder,
                comparisonGroupId,
                originalNoop,
                "infrastructure_exception",
                exc.getClass().getName(),
                exc.getMessage() == null ? "" : exc.getMessage(),
                startedAtEpochMs,
                endedAtEpochMs,
                elapsedMs(startedNs)
            );
        }
    }

    private static String failureClassification(
        boolean applySucceeded,
        boolean routeSucceeded,
        int unresolvedPinCount,
        int unroutedPinCount,
        Double criticalPathDelayPs,
        String exceptionClass
    ) {
        if (!applySucceeded) {
            return "apply_failed";
        }
        if (!routeSucceeded) {
            return "route_repair_failed";
        }
        if (unresolvedPinCount > 0 || unroutedPinCount > 0) {
            return "unrouted_or_unresolved_pins";
        }
        if (criticalPathDelayPs == null || !Double.isFinite(criticalPathDelayPs)) {
            return exceptionClass == null || exceptionClass.isEmpty()
                ? "timing_measurement_unavailable"
                : "timing_measurement_failed";
        }
        return "none";
    }

    private static long elapsedMs(long startedNs) {
        return Math.max(0L, (System.nanoTime() - startedNs) / 1_000_000L);
    }

    private static RouteRepairResult repairIfRequested(
        Design sandboxDesign,
        SandboxEditPlan plan
    ) {
        RouteRepairScopeSpec repairScope = plan == null ? null : plan.repairScope();
        if (
            repairScope == null
                || !repairScope.repairUnroutedPins()
        ) {
            return RouteRepairResult.notRun();
        }
        if (plan != null && !plan.netFanoutCuts().isEmpty()) {
            RwRouteRepairEvidence evidence = RouteRepair.repairFanoutUnroutedPinsWithRwRoute(
                sandboxDesign
            );
            String routeStatus = routeStatus(evidence);
            return new RouteRepairResult(
                routeStatus,
                routeRepairSucceeded(evidence, routeStatus),
                evidence.afterPins.size(),
                evidence.toMap()
            );
        }
        if (repairScope.affectedNetNames().isEmpty()) {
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
