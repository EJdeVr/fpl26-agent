package com.fpl26.rw.sandbox;

import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;
import com.fpl26.rw.edit.RouteRepair;
import com.xilinx.rapidwright.design.Design;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class SandboxWorker {
    private static final Object DESIGN_READ_LOCK = new Object();

    public SandboxMeasurement measureOriginal(
        Path originalDcp,
        SandboxEditPlan noopPlan,
        int candidateOrder,
        String comparisonGroupId
    ) {
        return measureOriginal(
            originalDcp,
            noopPlan,
            candidateOrder,
            comparisonGroupId,
            SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET
        );
    }

    public SandboxMeasurement measureOriginal(
        Path originalDcp,
        SandboxEditPlan noopPlan,
        int candidateOrder,
        String comparisonGroupId,
        int probeBudget
    ) {
        return measure(
            originalDcp,
            noopPlan == null ? SandboxEditPlan.noop("original_noop") : noopPlan,
            true,
            candidateOrder,
            comparisonGroupId,
            probeBudget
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
        return runEdit(
            originalDcp,
            plan,
            candidateOrder,
            comparisonGroupId,
            SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET
        );
    }

    public SandboxMeasurement runEdit(
        Path originalDcp,
        SandboxEditPlan plan,
        int candidateOrder,
        String comparisonGroupId,
        int probeBudget
    ) {
        return measure(
            originalDcp,
            plan,
            false,
            candidateOrder,
            comparisonGroupId,
            probeBudget
        );
    }

    private SandboxMeasurement measure(
        Path originalDcp,
        SandboxEditPlan plan,
        boolean originalNoop,
        int candidateOrder,
        String comparisonGroupId,
        int probeBudget
    ) {
        String candidateId = plan == null || plan.candidateId().isEmpty()
            ? "unnamed_sandbox_candidate"
            : plan.candidateId();
        long startedAtEpochMs = System.currentTimeMillis();
        long startedNs = System.nanoTime();
        try {
            Design sandboxDesign = readSandboxDesign(originalDcp);
            SandboxEditApplier.ApplySummary applySummary = originalNoop
                ? new SandboxEditApplier.ApplySummary(0, 0, 0)
                : SandboxEditApplier.apply(sandboxDesign, plan);
            SandboxRepairScopeAudit.ScopeSnapshot repairScopeBefore = originalNoop
                ? SandboxRepairScopeAudit.capture(null, SandboxEditPlan.noop("repair_scope_audit_noop"))
                : SandboxRepairScopeAudit.capture(sandboxDesign, plan);
            RouteRepairResult routeRepair = originalNoop
                ? RouteRepairResult.notRun()
                : repairIfRequested(sandboxDesign, plan);
            SandboxRepairScopeAudit repairScopeAudit = originalNoop
                ? SandboxRepairScopeAudit.notRun()
                : SandboxRepairScopeAudit.auditAfterRepair(
                    sandboxDesign,
                    plan,
                    repairScopeBefore,
                    routeRepair.routeRepairEvidence()
                );
            SandboxEditPlan timingPlan = withAuditSeeds(plan, repairScopeAudit);
            SandboxTimingMeasurement.TimingSnapshot timing =
                SandboxTimingMeasurement.measure(
                    sandboxDesign,
                    timingPlan,
                    probeBudget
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
                timing.skeletonWorstDelayPs(),
                timing.reliefWorstDelayPs(),
                timing.burdenWorstDelayPs(),
                timing.timingMode(),
                timing.timingStatus(),
                timing.selectedPathIndices(),
                timing.resolvedPathCount(),
                timing.unresolvedPathCount(),
                timing.resolvedSegmentCount(),
                timing.unresolvedSegmentCount(),
                timing.selectedPathTouchedEdit(),
                timing.selectedPathEditedSegmentCount(),
                timing.reliefPathCount(),
                timing.burdenProbeCount(),
                timing.resolvedBurdenProbeCount(),
                timing.unresolvedBurdenProbeCount(),
                timing.downstreamProbeCount(),
                timing.resolvedDownstreamProbeCount(),
                timing.unresolvedDownstreamProbeCount(),
                timing.downstreamWorstDelayPs(),
                timing.downstreamWorstPathId(),
                timing.worstPathKind(),
                timing.worstPathId(),
                timing.capStatus(),
                timing.capReason(),
                timing.capObject(),
                timing.capValue(),
                timing.capLimit(),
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
                    timing.skeletonWorstDelayPs(),
                    exceptionClass
                ),
                exceptionClass,
                exceptionMessage,
                routeRepairEvidenceWithAudit(
                    routeRepair.routeRepairEvidence(),
                    repairScopeAudit,
                    timing.probeCoverageSummary()
                )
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

    private static Design readSandboxDesign(Path originalDcp) {
        /*
         * Keep the worker designs independent, but serialize RapidWright's
         * checkpoint import. Parallel imports of the same DCP/EDIF bundle can
         * race inside RapidWright/Vivado EDIF handling and report a readable
         * sidecar as unusable. Once the Design is loaded, edit application,
         * route repair, and skeleton timing run independently per worker.
         */
        synchronized (DESIGN_READ_LOCK) {
            return Design.readCheckpoint(originalDcp);
        }
    }

    private static String failureClassification(
        boolean applySucceeded,
        boolean routeSucceeded,
        int unresolvedPinCount,
        int unroutedPinCount,
        Double skeletonDelayPs,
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
        if (skeletonDelayPs == null || !Double.isFinite(skeletonDelayPs)) {
            return exceptionClass == null || exceptionClass.isEmpty()
                ? "timing_measurement_unavailable"
                : "timing_measurement_failed";
        }
        return "none";
    }

    private static long elapsedMs(long startedNs) {
        return Math.max(0L, (System.nanoTime() - startedNs) / 1_000_000L);
    }

    private static SandboxEditPlan withAuditSeeds(
        SandboxEditPlan plan,
        SandboxRepairScopeAudit audit
    ) {
        if (plan == null || audit == null || audit.changedBranchSeeds().isEmpty()) {
            return plan;
        }
        List<SandboxAffectedBranchSeed> merged = new ArrayList<>(plan.affectedBranchSeeds());
        merged.addAll(audit.changedBranchSeeds());
        return plan.withAffectedBranchSeeds(merged);
    }

    private static Map<String, Object> routeRepairEvidenceWithAudit(
        Map<String, Object> routeRepairEvidence,
        SandboxRepairScopeAudit audit,
        Map<String, Object> probeCoverageSummary
    ) {
        Map<String, Object> values = new LinkedHashMap<>();
        if (routeRepairEvidence != null) {
            values.putAll(routeRepairEvidence);
        }
        values.put("repair_scope_audit", audit == null ? SandboxRepairScopeAudit.notRun().toMap() : audit.toMap());
        values.put(
            "probe_coverage_summary",
            probeCoverageSummary == null ? SandboxProbeCoverageSummary.empty().toMap() : probeCoverageSummary
        );
        return values;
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
        if (
            plan != null
                && (!plan.netFanoutCuts().isEmpty() || !plan.controlledFfClones().isEmpty())
        ) {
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
