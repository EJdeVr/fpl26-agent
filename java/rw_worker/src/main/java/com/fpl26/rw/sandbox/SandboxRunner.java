package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerTimingContext;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

public final class SandboxRunner {
    private static final String EXECUTION_MODE_SERIAL = "single_worker";
    private static final String EXECUTION_MODE_PARALLEL = "bounded_thread_pool";
    private static final String STAGE_POLICY = "prepare_diff_then_shared_union_timing_v1";

    public SandboxResult run(SandboxRequest request) {
        if (request == null || request.originalDcp() == null) {
            return SandboxResult.failed(
                "java.lang.IllegalArgumentException",
                "sandbox request requires original DCP"
            );
        }
        List<SandboxJob> editJobs = editJobsFor(request);
        int measurementJobCount = Math.max(1, editJobs.size() + 1);
        int workerCount = Math.min(Math.max(1, request.workerCount()), measurementJobCount);
        String executionMode = workerCount > 1 ? EXECUTION_MODE_PARALLEL : EXECUTION_MODE_SERIAL;

        SandboxPhysicalSnapshot originalSnapshot;
        try {
            originalSnapshot = new SandboxWorker().snapshotOriginal(request.originalDcp());
        } catch (RuntimeException exc) {
            return SandboxResult.failed(
                exc.getClass().getName(),
                exc.getMessage() == null ? "" : exc.getMessage()
            );
        }

        SandboxDesignCache designCache = new SandboxDesignCache(request.designCacheMemoryMb());
        List<SandboxCandidatePreparation> preparations = editJobs.isEmpty()
            ? List.of()
            : prepareCandidates(
                request,
                editJobs,
                originalSnapshot,
                designCache,
                workerCount
            );
        preparations.sort(
            Comparator
                .comparingInt(SandboxCandidatePreparation::candidateOrder)
                .thenComparing(SandboxCandidatePreparation::candidateId)
        );

        SandboxProbeUnionBuilder.Result probeUnion = SandboxProbeUnionBuilder.build(
            request.timingContext().criticalPaths(),
            candidateDiffContributions(preparations),
            new SandboxProbeUnionBuilder.Config(
                Math.max(1, request.timingContext().criticalPathCount()),
                256
            )
        );
        SandboxTimingIntent sharedIntent = timingIntentFromProbeUnion(
            request.timingContext(),
            probeUnion
        );

        List<MeasurementJob> measurementJobs = measurementJobsFor(
            request,
            preparations,
            sharedIntent
        );
        List<SandboxMeasurement> measurements = workerCount == 1
            ? measureSerial(request, measurementJobs, designCache)
            : measureParallel(request, measurementJobs, designCache, workerCount);
        measurements.sort(
            Comparator
                .comparingInt(SandboxMeasurement::candidateOrder)
                .thenComparing(SandboxMeasurement::candidateId)
        );
        SandboxComparator.Decision decision = SandboxComparator.chooseWinner(measurements);
        return new SandboxResult(
            decision.status(),
            decision.selectedCandidateId(),
            decision.originalNoopWon(),
            measurements,
            "",
            "",
            workerCount,
            executionMode,
            measurementJobs.size(),
            request.timingContext().criticalPathCount(),
            request.timingContext().criticalPathIndices(),
            decision.decisionKind(),
            decision.decisionReason(),
            decision.decisionMessage(),
            decision.noopWorstRwDelayPs(),
            decision.editWorstRwDelayPs(),
            decision.sandboxDeltaPs(),
            executionEvidence(
                originalSnapshot,
                preparations,
                probeUnion,
                designCache,
                request,
                measurementJobs.size()
            )
        );
    }

    private static List<SandboxJob> editJobsFor(SandboxRequest request) {
        List<SandboxJob> jobs = new ArrayList<>();
        int order = 1;
        for (SandboxEditPlan plan : request.editPlans()) {
            if (plan == null) {
                continue;
            }
            jobs.add(new SandboxJob(order++, plan, plan.candidateId()));
        }
        return List.copyOf(jobs);
    }

    private static List<SandboxCandidatePreparation> prepareCandidates(
        SandboxRequest request,
        List<SandboxJob> jobs,
        SandboxPhysicalSnapshot originalSnapshot,
        SandboxDesignCache designCache,
        int workerCount
    ) {
        if (workerCount <= 1) {
            List<SandboxCandidatePreparation> preparations = new ArrayList<>();
            SandboxWorker worker = new SandboxWorker();
            for (SandboxJob job : jobs) {
                preparations.add(prepareJob(worker, request, job, originalSnapshot, designCache));
            }
            return preparations;
        }
        ExecutorService executor = Executors.newFixedThreadPool(workerCount);
        try {
            List<Future<SandboxCandidatePreparation>> futures = new ArrayList<>();
            for (SandboxJob job : jobs) {
                futures.add(
                    executor.submit(
                        () -> prepareJob(
                            new SandboxWorker(),
                            request,
                            job,
                            originalSnapshot,
                            designCache
                        )
                    )
                );
            }
            List<SandboxCandidatePreparation> preparations = new ArrayList<>();
            for (int index = 0; index < futures.size(); index++) {
                SandboxJob job = jobs.get(index);
                try {
                    preparations.add(futures.get(index).get());
                } catch (InterruptedException exc) {
                    Thread.currentThread().interrupt();
                    preparations.add(preparationFailure(job, exc));
                } catch (ExecutionException exc) {
                    Throwable cause = exc.getCause() == null ? exc : exc.getCause();
                    preparations.add(preparationFailure(job, cause));
                }
            }
            return preparations;
        } finally {
            executor.shutdownNow();
        }
    }

    private static SandboxCandidatePreparation prepareJob(
        SandboxWorker worker,
        SandboxRequest request,
        SandboxJob job,
        SandboxPhysicalSnapshot originalSnapshot,
        SandboxDesignCache designCache
    ) {
        return worker.prepareCandidate(
            request.originalDcp(),
            job.plan(),
            job.candidateOrder(),
            job.comparisonGroupId(),
            originalSnapshot,
            designCache
        );
    }

    private static List<MeasurementJob> measurementJobsFor(
        SandboxRequest request,
        List<SandboxCandidatePreparation> preparations,
        SandboxTimingIntent sharedIntent
    ) {
        List<MeasurementJob> jobs = new ArrayList<>();
        jobs.add(
            MeasurementJob.noop(
                SandboxEditPlan.noop("original_noop", sharedIntent)
            )
        );
        Map<String, SandboxCandidatePreparation> preparationsById = new LinkedHashMap<>();
        for (SandboxCandidatePreparation preparation : preparations) {
            preparationsById.put(preparation.candidateId(), preparation);
        }
        for (SandboxEditPlan plan : request.editPlans()) {
            if (plan == null) {
                continue;
            }
            SandboxCandidatePreparation preparation = preparationsById.get(plan.candidateId());
            if (preparation == null) {
                continue;
            }
            jobs.add(
                MeasurementJob.edit(
                    preparation,
                    plan.withTimingIntent(
                        mergeProbeUnionTimingIntent(sharedIntent, plan.timingIntent())
                    )
                )
            );
        }
        return List.copyOf(jobs);
    }

    private static List<SandboxMeasurement> measureSerial(
        SandboxRequest request,
        List<MeasurementJob> jobs,
        SandboxDesignCache designCache
    ) {
        List<SandboxMeasurement> measurements = new ArrayList<>();
        SandboxWorker worker = new SandboxWorker();
        for (MeasurementJob job : jobs) {
            measurements.add(measureJob(worker, request, job, designCache));
        }
        return measurements;
    }

    private static List<SandboxMeasurement> measureParallel(
        SandboxRequest request,
        List<MeasurementJob> jobs,
        SandboxDesignCache designCache,
        int workerCount
    ) {
        ExecutorService executor = Executors.newFixedThreadPool(workerCount);
        try {
            List<Future<SandboxMeasurement>> futures = new ArrayList<>();
            for (MeasurementJob job : jobs) {
                futures.add(
                    executor.submit(() -> measureJob(new SandboxWorker(), request, job, designCache))
                );
            }
            List<SandboxMeasurement> measurements = new ArrayList<>();
            for (int index = 0; index < futures.size(); index++) {
                MeasurementJob job = jobs.get(index);
                try {
                    measurements.add(futures.get(index).get());
                } catch (InterruptedException exc) {
                    Thread.currentThread().interrupt();
                    measurements.add(measurementFailure(job, exc));
                } catch (ExecutionException exc) {
                    Throwable cause = exc.getCause() == null ? exc : exc.getCause();
                    measurements.add(measurementFailure(job, cause));
                }
            }
            return measurements;
        } finally {
            executor.shutdownNow();
        }
    }

    private static SandboxMeasurement measureJob(
        SandboxWorker worker,
        SandboxRequest request,
        MeasurementJob job,
        SandboxDesignCache designCache
    ) {
        if (job.originalNoop()) {
            return worker.measureOriginal(
                request.originalDcp(),
                job.plan(),
                0,
                ""
            );
        }
        return worker.measurePreparedCandidate(
            request.originalDcp(),
            job.preparation(),
            job.plan(),
            designCache
        );
    }

    private static List<SandboxProbeUnionBuilder.CandidateDiffContribution> candidateDiffContributions(
        List<SandboxCandidatePreparation> preparations
    ) {
        List<SandboxProbeUnionBuilder.CandidateDiffContribution> contributions = new ArrayList<>();
        for (SandboxCandidatePreparation preparation : preparations) {
            if (preparation != null && preparation.succeeded()) {
                contributions.add(
                    new SandboxProbeUnionBuilder.CandidateDiffContribution(
                        preparation.candidateId(),
                        preparation.physicalDiff()
                    )
                );
            }
        }
        return List.copyOf(contributions);
    }

    private static SandboxTimingIntent timingIntentFromProbeUnion(
        WorkerTimingContext timingContext,
        SandboxProbeUnionBuilder.Result probeUnion
    ) {
        LinkedHashSet<String> affectedNetNames = new LinkedHashSet<>();
        LinkedHashSet<String> reroutedNetNames = new LinkedHashSet<>();
        LinkedHashSet<String> movedCellNames = new LinkedHashSet<>();
        LinkedHashSet<String> movedPinNames = new LinkedHashSet<>();
        LinkedHashSet<String> movedSinkPinNames = new LinkedHashSet<>();
        LinkedHashSet<String> createdOrDestinationNetNames = new LinkedHashSet<>();
        LinkedHashSet<String> burdenedExistingNetNames = new LinkedHashSet<>();
        LinkedHashSet<String> boundaryNetNames = new LinkedHashSet<>();
        LinkedHashSet<BurdenProbePath> burdenProbePaths = new LinkedHashSet<>();
        LinkedHashSet<String> burdenProbeSinkPinNames = new LinkedHashSet<>();
        if (probeUnion != null) {
            for (SandboxProbeSpec probe : probeUnion.probes()) {
                if (probe == null) {
                    continue;
                }
                String kind = probe.kind();
                String netName = probe.netName();
                if (SandboxProbeSpec.CHANGED_NET_BRANCH.equals(kind)) {
                    add(affectedNetNames, netName);
                } else if (SandboxProbeSpec.REROUTE_ONLY_BRANCH.equals(kind)) {
                    add(reroutedNetNames, netName);
                } else if (SandboxProbeSpec.RETAINED_SOURCE_DOWNSTREAM.equals(kind)) {
                    add(affectedNetNames, netName);
                } else if (SandboxProbeSpec.CREATED_DRIVER_PATH.equals(kind)) {
                    add(createdOrDestinationNetNames, netName);
                } else if (SandboxProbeSpec.BOUNDARY_BURDEN.equals(kind)) {
                    add(boundaryNetNames, netName);
                } else if (SandboxProbeSpec.DESTINATION_EXISTING_BURDEN.equals(kind)) {
                    add(burdenedExistingNetNames, netName);
                } else if (SandboxProbeSpec.MOVED_SINK_DOWNSTREAM.equals(kind)) {
                    add(affectedNetNames, netName);
                    add(movedSinkPinNames, probe.seedPin());
                    add(movedSinkPinNames, probe.sinkPin());
                    add(movedPinNames, probe.seedPin());
                } else if (SandboxProbeSpec.SITE_MOVE_INPUT_OUTPUT.equals(kind)) {
                    add(movedCellNames, probe.cellName());
                }
                if (!probe.sourcePin().isEmpty() && !probe.sinkPin().isEmpty()) {
                    burdenProbePaths.add(
                        new BurdenProbePath(
                            netName,
                            probe.sourcePin(),
                            probe.sinkPin(),
                            kind
                        )
                    );
                    add(burdenProbeSinkPinNames, probe.sinkPin());
                }
            }
        }
        return new SandboxTimingIntent(
            timingContext == null ? List.of() : timingContext.criticalPaths(),
            List.copyOf(affectedNetNames),
            List.copyOf(reroutedNetNames),
            List.copyOf(movedCellNames),
            List.copyOf(movedPinNames),
            List.copyOf(movedSinkPinNames),
            List.copyOf(createdOrDestinationNetNames),
            List.copyOf(burdenedExistingNetNames),
            List.copyOf(boundaryNetNames),
            List.copyOf(burdenProbePaths),
            List.copyOf(burdenProbeSinkPinNames),
            List.of(),
            List.of()
        );
    }

    private static SandboxTimingIntent mergeProbeUnionTimingIntent(
        SandboxTimingIntent sharedIntent,
        SandboxTimingIntent editIntent
    ) {
        SandboxTimingIntent shared = sharedIntent == null
            ? SandboxTimingIntent.empty()
            : sharedIntent;
        SandboxTimingIntent edit = editIntent == null
            ? SandboxTimingIntent.empty()
            : editIntent;
        return new SandboxTimingIntent(
            shared.criticalPaths(),
            union(shared.affectedNetNames(), edit.affectedNetNames()),
            union(shared.reroutedNetNames(), edit.reroutedNetNames()),
            union(shared.movedCellNames(), edit.movedCellNames()),
            union(shared.movedPinNames(), edit.movedPinNames()),
            union(shared.movedSinkPinNames(), edit.movedSinkPinNames()),
            union(shared.createdOrDestinationNetNames(), edit.createdOrDestinationNetNames()),
            union(shared.burdenedExistingNetNames(), edit.burdenedExistingNetNames()),
            union(shared.boundaryNetNames(), edit.boundaryNetNames()),
            unionBurdenProbePaths(shared.burdenProbePaths(), edit.burdenProbePaths()),
            union(shared.burdenProbeSinkPinNames(), edit.burdenProbeSinkPinNames()),
            edit.pathPinRemaps(),
            edit.netRemaps()
        );
    }

    private static Map<String, Object> executionEvidence(
        SandboxPhysicalSnapshot originalSnapshot,
        List<SandboxCandidatePreparation> preparations,
        SandboxProbeUnionBuilder.Result probeUnion,
        SandboxDesignCache designCache,
        SandboxRequest request,
        int measurementJobCount
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("sandbox_execution_stage_policy", STAGE_POLICY);
        evidence.put("sandbox_original_snapshot_count", 1);
        evidence.put("sandbox_original_snapshot", originalSnapshot.toMap());
        evidence.put("sandbox_preparation_count", preparations.size());
        List<Map<String, Object>> preparationRows = new ArrayList<>();
        for (SandboxCandidatePreparation preparation : preparations) {
            preparationRows.add(preparation.toMap());
        }
        evidence.put("sandbox_candidate_preparations", preparationRows);
        evidence.put("sandbox_probe_union", probeUnion.toMap());
        evidence.put("sandbox_probe_union_digest", probeUnion.probeUnionDigest());
        evidence.put("sandbox_probe_union_size", probeUnion.probes().size());
        evidence.put("sandbox_design_cache_memory_mb", request.designCacheMemoryMb());
        evidence.put("sandbox_design_cache", designCache.toMap());
        evidence.put("sandbox_measurement_job_count", measurementJobCount);
        return evidence;
    }

    private static SandboxCandidatePreparation preparationFailure(SandboxJob job, Throwable exc) {
        long now = System.currentTimeMillis();
        return new SandboxCandidatePreparation(
            job.plan() == null || job.plan().candidateId().isEmpty()
                ? "unnamed_sandbox_candidate"
                : job.plan().candidateId(),
            job.candidateOrder(),
            job.comparisonGroupId(),
            job.plan(),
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
            now,
            now,
            0L,
            "infrastructure_exception",
            exc.getClass().getName(),
            exc.getMessage() == null ? "" : exc.getMessage(),
            Map.of()
        );
    }

    private static SandboxMeasurement measurementFailure(MeasurementJob job, Throwable exc) {
        long now = System.currentTimeMillis();
        String candidateId = job.originalNoop()
            ? "original_noop"
            : job.preparation() == null || job.preparation().candidateId().isEmpty()
                ? "unnamed_sandbox_candidate"
                : job.preparation().candidateId();
        return SandboxMeasurement.failure(
            candidateId,
            job.originalNoop() ? 0 : job.preparation().candidateOrder(),
            job.originalNoop() || job.preparation() == null ? "" : job.preparation().comparisonGroupId(),
            job.originalNoop(),
            "infrastructure_exception",
            exc.getClass().getName(),
            exc.getMessage() == null ? "" : exc.getMessage(),
            now,
            now,
            0L
        );
    }

    private static List<String> union(Collection<String> left, Collection<String> right) {
        LinkedHashSet<String> values = new LinkedHashSet<>();
        addAll(values, left);
        addAll(values, right);
        return List.copyOf(values);
    }

    private static List<BurdenProbePath> unionBurdenProbePaths(
        Collection<BurdenProbePath> left,
        Collection<BurdenProbePath> right
    ) {
        LinkedHashSet<BurdenProbePath> values = new LinkedHashSet<>();
        addAllBurdenProbePaths(values, left);
        addAllBurdenProbePaths(values, right);
        return List.copyOf(values);
    }

    private static void addAll(Set<String> target, Collection<String> values) {
        if (target == null || values == null) {
            return;
        }
        for (String value : values) {
            add(target, value);
        }
    }

    private static void add(Set<String> target, String value) {
        if (target != null && value != null && !value.isEmpty()) {
            target.add(value);
        }
    }

    private static void addAllBurdenProbePaths(
        Set<BurdenProbePath> target,
        Collection<BurdenProbePath> values
    ) {
        if (target == null || values == null) {
            return;
        }
        for (BurdenProbePath value : values) {
            if (
                value != null
                    && !value.sourcePinName().isEmpty()
                    && !value.sinkPinName().isEmpty()
            ) {
                target.add(value);
            }
        }
    }

    private record SandboxJob(
        int candidateOrder,
        SandboxEditPlan plan,
        String comparisonGroupId
    ) {
        private SandboxJob {
            comparisonGroupId = comparisonGroupId == null ? "" : comparisonGroupId;
        }
    }

    private record MeasurementJob(
        boolean originalNoop,
        SandboxEditPlan plan,
        SandboxCandidatePreparation preparation
    ) {
        private static MeasurementJob noop(SandboxEditPlan plan) {
            return new MeasurementJob(true, plan, null);
        }

        private static MeasurementJob edit(
            SandboxCandidatePreparation preparation,
            SandboxEditPlan plan
        ) {
            return new MeasurementJob(false, plan, preparation);
        }
    }
}
