package com.fpl26.rw.sandbox;

import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;
import com.fpl26.rw.edit.RouteRepair;
import com.xilinx.rapidwright.design.Design;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class SandboxWorker {
    public SandboxMeasurement measureOriginal(Path originalDcp) {
        return measureOriginal(originalDcp, List.of());
    }

    public SandboxMeasurement measureOriginal(
        Path originalDcp,
        Collection<String> affectedNetNames
    ) {
        return measure(
            originalDcp,
            SandboxEditPlan.noop("original_noop"),
            true,
            affectedNetNames
        );
    }

    public SandboxMeasurement runEdit(Path originalDcp, SandboxEditPlan plan) {
        return measure(
            originalDcp,
            plan,
            false,
            plan == null || plan.repairScope() == null
                ? List.of()
                : plan.repairScope().affectedNetNames()
        );
    }

    private SandboxMeasurement measure(
        Path originalDcp,
        SandboxEditPlan plan,
        boolean originalNoop,
        Collection<String> timingNetNames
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
                : repairIfRequested(sandboxDesign, plan);
            SandboxTimingMeasurement.TimingSnapshot timing =
                SandboxTimingMeasurement.measure(
                    sandboxDesign,
                    timingNetNames == null ? List.of() : timingNetNames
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
                timing.timingScope(),
                timing.delaySource(),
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

    public static List<String> affectedNetUnion(Collection<SandboxEditPlan> plans) {
        Set<String> names = new LinkedHashSet<>();
        if (plans != null) {
            for (SandboxEditPlan plan : plans) {
                if (plan == null || plan.repairScope() == null) {
                    continue;
                }
                for (String name : plan.repairScope().affectedNetNames()) {
                    if (name != null && !name.isEmpty()) {
                        names.add(name);
                    }
                }
            }
        }
        return new ArrayList<>(names);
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
