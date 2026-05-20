package com.fpl26.rw.sandbox;

import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;
import com.fpl26.rw.edit.RouteRepair;
import com.xilinx.rapidwright.design.Design;

import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class SandboxWorker {
    private static final Object DESIGN_READ_LOCK = new Object();

    public SandboxPhysicalSnapshot snapshotOriginal(Path originalDcp) {
        return SandboxPhysicalSnapshot.fromDesign(readSandboxDesign(originalDcp));
    }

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

    public SandboxCandidatePreparation prepareCandidate(
        Path originalDcp,
        SandboxEditPlan plan,
        int candidateOrder,
        String comparisonGroupId,
        SandboxPhysicalSnapshot originalSnapshot,
        SandboxDesignCache designCache
    ) {
        String candidateId = plan == null || plan.candidateId().isEmpty()
            ? "unnamed_sandbox_candidate"
            : plan.candidateId();
        long startedAtEpochMs = System.currentTimeMillis();
        long startedNs = System.nanoTime();
        try {
            Design sandboxDesign = readSandboxDesign(originalDcp);
            SandboxEditApplier.ApplySummary applySummary =
                SandboxEditApplier.apply(sandboxDesign, plan);
            RouteRepairResult routeRepair = repairIfRequested(sandboxDesign, plan);
            SandboxPhysicalSnapshot editedSnapshot =
                SandboxPhysicalSnapshot.fromDesign(sandboxDesign);
            SandboxPhysicalDiff diff = SandboxPhysicalDiff.between(
                originalSnapshot,
                editedSnapshot
            );
            long estimatedMemoryMb = SandboxDesignCache.estimateDesignMemoryMb(
                originalDcp,
                editedSnapshot
            );
            boolean routeSucceeded = routeRepair.routeRepairSucceeded();
            boolean cached = routeSucceeded
                && designCache != null
                && designCache.putIfRoom(
                    cacheKey(candidateOrder, candidateId),
                    sandboxDesign,
                    estimatedMemoryMb
                );
            long endedAtEpochMs = System.currentTimeMillis();
            return new SandboxCandidatePreparation(
                candidateId,
                candidateOrder,
                comparisonGroupId,
                plan,
                true,
                routeSucceeded,
                routeRepair.routeRepairStatus(),
                routeRepair.unroutedPinCountAfter(),
                applySummary.changedCells(),
                applySummary.changedNets(),
                applySummary.changedSinks(),
                diff,
                cached,
                estimatedMemoryMb,
                startedAtEpochMs,
                endedAtEpochMs,
                elapsedMs(startedNs),
                failureClassification(
                    true,
                    routeSucceeded,
                    0,
                    routeRepair.unroutedPinCountAfter(),
                    routeSucceeded ? 0.0d : null,
                    ""
                ),
                "",
                "",
                routeRepair.routeRepairEvidence()
            );
        } catch (RuntimeException exc) {
            long endedAtEpochMs = System.currentTimeMillis();
            return new SandboxCandidatePreparation(
                candidateId,
                candidateOrder,
                comparisonGroupId,
                plan,
                false,
                false,
                "failed",
                0,
                0,
                0,
                0,
                null,
                false,
                0L,
                startedAtEpochMs,
                endedAtEpochMs,
                elapsedMs(startedNs),
                "infrastructure_exception",
                exc.getClass().getName(),
                exc.getMessage() == null ? "" : exc.getMessage(),
                Map.of()
            );
        }
    }

    public SandboxMeasurement measurePreparedCandidate(
        Path originalDcp,
        SandboxCandidatePreparation preparation,
        SandboxEditPlan timingPlan,
        SandboxDesignCache designCache
    ) {
        if (preparation == null) {
            return SandboxMeasurement.failure(
                "unnamed_sandbox_candidate",
                false,
                "java.lang.IllegalArgumentException",
                "missing sandbox candidate preparation"
            );
        }
        SandboxEditPlan plan = timingPlan == null ? preparation.plan() : timingPlan;
        if (!preparation.succeeded()) {
            return preparation.toFailedMeasurement();
        }
        Design cachedDesign = designCache == null
            ? null
            : designCache.take(cacheKey(preparation.candidateOrder(), preparation.candidateId()));
        if (cachedDesign == null) {
            return runEdit(
                originalDcp,
                plan,
                preparation.candidateOrder(),
                preparation.comparisonGroupId()
            );
        }
        return measurePreparedDesign(
            cachedDesign,
            preparation,
            plan,
            true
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
            Design sandboxDesign = readSandboxDesign(originalDcp);
            SandboxEditApplier.ApplySummary applySummary = originalNoop
                ? new SandboxEditApplier.ApplySummary(0, 0, 0)
                : SandboxEditApplier.apply(sandboxDesign, plan);
            RouteRepairResult routeRepair = originalNoop
                ? RouteRepairResult.notRun()
                : repairIfRequested(sandboxDesign, plan);
            SandboxTimingMeasurement.TimingSnapshot timing =
                SandboxTimingMeasurement.measure(
                    sandboxDesign,
                    plan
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

    private SandboxMeasurement measurePreparedDesign(
        Design sandboxDesign,
        SandboxCandidatePreparation preparation,
        SandboxEditPlan plan,
        boolean cacheHit
    ) {
        String candidateId = preparation.candidateId().isEmpty()
            ? "unnamed_sandbox_candidate"
            : preparation.candidateId();
        long startedAtEpochMs = System.currentTimeMillis();
        long startedNs = System.nanoTime();
        try {
            SandboxTimingMeasurement.TimingSnapshot timing =
                SandboxTimingMeasurement.measure(
                    sandboxDesign,
                    plan
                );
            String exceptionClass = timing.exceptionClass();
            String exceptionMessage = timing.exceptionMessage();
            long endedAtEpochMs = System.currentTimeMillis();
            return new SandboxMeasurement(
                candidateId,
                preparation.candidateOrder(),
                preparation.comparisonGroupId(),
                false,
                true,
                preparation.routeRepairSucceeded(),
                preparation.routeRepairStatus(),
                0,
                preparation.unroutedPinCount(),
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
                preparation.changedCells(),
                preparation.changedNets(),
                preparation.changedSinks(),
                startedAtEpochMs,
                endedAtEpochMs,
                elapsedMs(startedNs),
                failureClassification(
                    true,
                    preparation.routeRepairSucceeded(),
                    0,
                    preparation.unroutedPinCount(),
                    timing.skeletonWorstDelayPs(),
                    exceptionClass
                ),
                exceptionClass,
                exceptionMessage,
                routeRepairEvidenceWithCache(preparation.routeRepairEvidence(), cacheHit)
            );
        } catch (RuntimeException exc) {
            long endedAtEpochMs = System.currentTimeMillis();
            return SandboxMeasurement.failure(
                candidateId,
                preparation.candidateOrder(),
                preparation.comparisonGroupId(),
                false,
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

    private static String cacheKey(int candidateOrder, String candidateId) {
        return Math.max(0, candidateOrder) + "|" + (candidateId == null ? "" : candidateId);
    }

    private static Map<String, Object> routeRepairEvidenceWithCache(
        Map<String, Object> routeRepairEvidence,
        boolean cacheHit
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        if (routeRepairEvidence != null) {
            evidence.putAll(routeRepairEvidence);
        }
        evidence.put("sandbox_design_cache_hit", cacheHit);
        return evidence;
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
